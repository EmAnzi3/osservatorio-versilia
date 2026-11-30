#!/usr/bin/env python3
"""Confronto Toscana/Italia dell'affluenza per le consultazioni sovracomunali dell'archivio.

Fonte: open data Eligendo (Ministero dell'Interno, DAIT), un archivio ZIP per consultazione
(https://dait.interno.gov.it/documenti/opendata/<tipo>/<tipo>-<data>.zip). Da ogni archivio si
legge il file degli scrutini a livello di Comune (o di collegio e Comune), si tiene una sola riga
per unità territoriale (i file ripetono elettori e votanti per ogni lista o candidato) e si
sommano elettori e votanti della Toscana e dell'Italia (territorio nazionale, senza la
circoscrizione Estero). Le stesse regole devono riprodurre, Comune per Comune, gli elettori e i
votanti dell'archivio pubblicato per i sette Comuni: se un solo valore differisce lo snapshot
non viene scritto.

Le Regionali hanno solo il confronto Toscana; le Comunali non hanno confronto (consultazioni
locali, date diverse nei sette Comuni).

Uso: turnout_benchmark.py --zips DIR [--archive data/affluenza] [--output FILE]
"""
from __future__ import annotations

import argparse
import base64
import csv
import gzip
import hashlib
import io
import json
import re
import sys
import unicodedata
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "data" / "affluenza"
OUTPUT = ROOT / "data" / "source-snapshots" / "eligendo-affluenza-benchmark.json"
BASE_URL = "https://dait.interno.gov.it/documenti/opendata"
FAMILY_TYPE = {
    "politiche_camera": "camera",
    "europee": "europee",
    "regionali_toscana": "regionali",
    "referendum": "referendum",
}
VERSILIA = {
    "CAMAIORE": "046005",
    "FORTE DEI MARMI": "046013",
    "MASSAROSA": "046018",
    "PIETRASANTA": "046024",
    "SERAVEZZA": "046028",
    "STAZZEMA": "046030",
    "VIAREGGIO": "046033",
}
# Circoscrizioni della Camera fino al 1992: le tre circoscrizioni toscane coprono esattamente la regione.
TUSCAN_CIRCS_1948_1992 = {"FIRENZE-PISTOIA", "PISA-LIVORNO-LUCCA-MASSA E CARRARA", "PISA-LIVORNO-LUCCA-MASSA CARRARA", "SIENA-AREZZO-GROSSETO"}
TUSCAN_PROVINCES = {"MASSA-CARRARA", "MASSA CARRARA", "MASSA E CARRARA", "LUCCA", "PISTOIA", "FIRENZE", "PRATO", "LIVORNO", "PISA", "AREZZO", "SIENA", "GROSSETO"}
# Confronto dell'indicatore del catalogo (ultima consultazione sovracomunale), applicato in build.
METRICS = ("voterTurnout",)
BENCHMARK = "data/source-snapshots/eligendo-affluenza-benchmark.json"
LATEST_EVENT = "referendum-20260322-q1"
REFERENDUM_1985_HEADER = ["REGIONE", "PROVINCIA", "COMUNE", "NUM_REFERENDUM", "QUESITO", "ELETTORI", "ELETTORI_MASCHI", "VOTANTI", "VOTANTI_MASCHI", "NUMVOTISI", "NUMVOTINO", "SCHEDE_BIANCHE"]


class TurnoutBenchmarkError(RuntimeError):
    pass


def norm(text) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text.replace("﻿", "")).strip().upper()


def number(value) -> int:
    text = str(value if value is not None else "").strip().strip('"')
    if not text:
        raise TurnoutBenchmarkError("valore vuoto")
    return int(float(text.replace(".", "").replace(",", "."))) if "," in text else int(float(text))


def load_archive(path: Path) -> dict:
    parts = sorted(path.glob("archive-v2-*.b64"))
    if not parts:
        raise TurnoutBenchmarkError(f"archivio non trovato in {path}")
    raw = base64.b64decode("".join(p.read_text().strip() for p in parts))
    return json.loads(gzip.decompress(raw))


def text_rows(zf: zipfile.ZipFile, member: str, header: list[str] | None = None, skip: int = 0) -> list[dict]:
    data = zf.read(member)
    text = data.decode("utf-8-sig") if data[:3] == b"\xef\xbb\xbf" else None
    if text is None:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("latin-1")
    lines = text.splitlines()[skip:]
    first = lines[0]
    delimiter = "\t" if first.count("\t") > first.count(";") else ";"
    reader = csv.reader(lines, delimiter=delimiter, quotechar='"')
    rows = list(reader)
    if header is None:
        header, rows = rows[0], rows[1:]
    header = [norm(h) for h in header]
    return [dict(zip(header, r)) for r in rows if r and any(c.strip() for c in r)]


def xlsx_rows(zf: zipfile.ZipFile, member: str) -> list[dict]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(zf.read(member)), read_only=True)
    it = wb.worksheets[0].iter_rows(values_only=True)
    header = [norm(h) for h in next(it)]
    return [dict(zip(header, r)) for r in it if r and any(c is not None for c in r)]


def member(zf: zipfile.ZipFile, pattern: str) -> str:
    found = [n for n in zf.namelist() if re.search(pattern, n, re.I)]
    if len(found) != 1:
        raise TurnoutBenchmarkError(f"file {pattern!r}: {len(found)} corrispondenze in {zf.filename}")
    return found[0]


def pick(row: dict, *names: str):
    for name in names:
        if name in row:
            return row[name]
    raise TurnoutBenchmarkError(f"colonne {names} assenti: {sorted(row)[:20]}")


def units(kind: str, date: str, zf: zipfile.ZipFile, question: str | None) -> list[dict]:
    """Unità territoriali (una per riga logica): area toscana, comune, elettori, votanti."""
    out: dict[tuple, dict] = {}
    empty: set[tuple] = set()

    def add(key, tuscany, comune, electors, voters):
        if str(electors if electors is not None else "").strip() == "":
            # Comune senza elettori nel file (per esempio istituito dopo la consultazione): solo se non ha votanti.
            if str(voters if voters is not None else "").strip() not in ("", "0"):
                raise TurnoutBenchmarkError(f"{kind} {date}: votanti senza elettori per {key}")
            empty.add(key)
            return
        unit = {"tuscany": tuscany, "comune": norm(comune), "electors": number(electors), "voters": number(voters)}
        if key in out:
            if (out[key]["electors"], out[key]["voters"]) != (unit["electors"], unit["voters"]):
                raise TurnoutBenchmarkError(f"{kind} {date}: valori diversi per la stessa unità {key}")
            return
        out[key] = unit

    year = int(date[:4])
    if kind == "camera" and year <= 1992:
        for r in text_rows(zf, member(zf, rf"^camera-{date}\.txt$")):
            circ = norm(r["CIRCOSCRIZIONE"])
            add((circ, norm(r["PROVINCIA"]), norm(r["COMUNE"])), circ in TUSCAN_CIRCS_1948_1992, r["COMUNE"], r["ELETTORI"], r["VOTANTI"])
    elif kind == "camera" and year <= 2001:
        # Scheda proporzionale, come l'archivio; la Valle d'Aosta (solo collegio uninominale) dal file degli scrutini uninominali.
        for r in text_rows(zf, member(zf, r"_Proporzionale\.txt$")):
            circ = norm(r["CIRCOSCRIZIONE"])
            add((circ, norm(r["COLLEGIO"]), norm(r["COMUNE"])), circ == "TOSCANA", r["COMUNE"], r["ELETTORI"], r["VOTANTI"])
        for r in text_rows(zf, member(zf, r"Uninom_Scrutini\.txt$")):
            if norm(r["CIRC"]) == "VALLE D'AOSTA":
                add(("VALLE D'AOSTA", norm(r["COLL"]), norm(r["COMUNE"])), False, r["COMUNE"], r["ELETTORITOT"], r["NUMVOTANTITOTALI"])
    elif kind == "camera" and year <= 2013:
        for r in text_rows(zf, member(zf, r"camera_italia-\d+\.txt$")):
            circ = norm(r["CIRCOSCRIZIONE"])
            add((circ, norm(r["PROVINCIA"]), norm(r["COMUNE"])), circ == "TOSCANA", r["COMUNE"], r["ELETTORI"], r["VOTANTI"])
        for r in text_rows(zf, member(zf, r"camera_vaosta-\d+\.txt$")):
            add(("VALLE D'AOSTA", norm(r["COLLEGIO"]), norm(r["COMUNE"])), False, r["COMUNE"], r["ELETTORI_TOTALI"], r["VOTANTI_TOTALI"])
    elif kind == "camera" and year == 2018:
        for r in text_rows(zf, member(zf, r"Camera2018_livComune\.txt$")):
            circ = norm(r["CIRCOSCRIZIONE"])
            add((circ, norm(r["COLLEGIOPLURINOMINALE"]), norm(r["COLLEGIOUNINOMINALE"]), norm(r["COMUNE"])), circ == "TOSCANA", r["COMUNE"], r["ELETTORI"], r["VOTANTI"])
        for r in text_rows(zf, member(zf, r"Scrutini_VAosta_LivCollUninom\.txt$")):
            add(("VALLE D'AOSTA", norm(r["COLLEGIO"])), False, "", r["NUMELETTORITOTALI"], r["NUMVOTANTITOTALI"])
    elif kind == "camera":
        for r in text_rows(zf, member(zf, r"_Italia_LivComune\.csv$")):
            circ = norm(r["CIRC-REG"])
            add((circ, norm(r["COLLPLURI"]), norm(r["COLLUNINOM"]), norm(r["COMUNE"])), circ == "TOSCANA", r["COMUNE"], r["ELETTORITOT"], r["VOTANTITOT"])
        for r in text_rows(zf, member(zf, r"_VAosta_LivComune_Scrutini\.csv$")):
            add(("VALLE D'AOSTA", norm(r["DENOMINAZIONE"])), False, r["DENOMINAZIONE"], r["ELETTORITOTALI"], r["VOTANTITOTALI"])
    elif kind == "europee" and year == 2024:
        for r in text_rows(zf, member(zf, r"EUROPEE_SCRUTINI&LISTE_ITALIA_LivComune\.csv$")):
            reg = norm(r["DESCREGIONE"])
            add((norm(r["DESCCIRCEUROPEA"]), reg, norm(r["DESCPROVINCIA"]), norm(r["DESCCOMUNE"])), reg == "TOSCANA", r["DESCCOMUNE"], r["ELETTORI"], r["VOTANTI"])
    elif kind == "europee":
        for r in text_rows(zf, member(zf, rf"^europee-{date}\.txt$")):
            reg = norm(pick(r, "REGIONE", "DESCRREG"))
            com = pick(r, "COMUNE", "DESCRCOMUNE")
            add((norm(pick(r, "CIRCOSCRIZIONE", "DESCRCIRC")), reg, norm(pick(r, "PROVINCIA", "DESCRPROV")), norm(com)), reg == "TOSCANA", com, r["ELETTORI"], r["VOTANTI"])
    elif kind == "regionali" and year == 2020:
        for r in xlsx_rows(zf, member(zf, r"RegionaliToscana_Scrutini\.xlsx$")):
            add((norm(r["CIRC"]), norm(r["PROV"]), norm(r["COMUNE"])), True, r["COMUNE"], r["ELETTORITOT"], r["VOTANTITOT"])
    elif kind == "regionali" and year == 2025:
        for r in text_rows(zf, member(zf, r"^20251012_REGIONALI_TOSCANA_SCRUTINI\.csv$")):
            add((norm(r["CIRCOSCRIZIONE"]), norm(r["COMUNE"])), True, r["COMUNE"], r["ELETTORI"], r["VOTANTI"])
    elif kind == "regionali":
        for r in text_rows(zf, member(zf, rf"^regionali-{date}\.txt$")):
            if norm(r["REGIONE"]) != "TOSCANA":
                continue
            add((norm(r.get("CIRCOSCRIZIONE", "")), norm(r["PROVINCIA"]), norm(r["COMUNE"])), True, r["COMUNE"], r["ELETTORI"], r["VOTANTI"])
    elif kind == "referendum" and year == 2022:
        for r in text_rows(zf, member(zf, rf"Scrutini_quesito{question}\.csv$")):
            reg = norm(r["REGIONE"])
            add((reg, norm(r["PROVINCIA"]), norm(r["COMUNE"])), reg == "TOSCANA", r["COMUNE"], r["ELETTORI"], r["VOTANTI"])
    elif kind == "referendum" and year == 2025:
        for r in text_rows(zf, member(zf, r"Referendum_LivComune\.csv$")):
            if str(number(r["NUMQUESITO"])) != question:
                continue
            reg = norm(r["REGIONE"])
            add((reg, norm(r["PROVINCIA"]), norm(r["COMUNE"])), reg == "TOSCANA", r["COMUNE"], r["ELETTORITOT"], r["VOTANTITOT"])
    elif kind == "referendum" and year == 2026:
        for r in text_rows(zf, member(zf, r"OpenData_LivComune\.csv$"), skip=1):
            reg = norm(r["REG"])
            add((reg, norm(r["PROV"]), norm(r["COM"])), reg == "TOSCANA", r["COM"], r["ELETTORITOTALI"], r["NUMVOTANTITOTALI"])
    elif kind == "referendum":
        name = member(zf, rf"referendum-{date}\.txt$")
        header = REFERENDUM_1985_HEADER if date == "19850609" else None
        for r in text_rows(zf, name, header=header):
            if question is not None and str(number(r["NUM_REFERENDUM"])) != question:
                continue
            reg = norm(r["REGIONE"])
            add((reg, norm(r["PROVINCIA"]), norm(r["COMUNE"])), reg == "TOSCANA", r["COMUNE"], r["ELETTORI"], r["VOTANTI"])
    else:
        raise TurnoutBenchmarkError(f"consultazione non prevista: {kind} {date}")
    if not out:
        raise TurnoutBenchmarkError(f"{kind} {date} quesito {question}: nessuna riga")
    if empty & set(out):
        raise TurnoutBenchmarkError(f"{kind} {date}: unità sia vuote sia valorizzate")
    return list(out.values()), len(empty)


def totals(items: list[dict]) -> dict:
    electors = sum(u["electors"] for u in items)
    voters = sum(u["voters"] for u in items)
    return {"electors": electors, "voters": voters, "turnout": round(voters / electors * 100, 4)}


def event_benchmark(kind: str, event: dict, zf: zipfile.ZipFile) -> dict:
    question = event.get("questionId")
    if kind == "referendum" and question is None:
        question = "1"
    qnum = None if question is None else str(int(float(str(question).replace(",", "."))))
    rows, skipped = units(kind, event["date"], zf, qnum)
    # Controllo: i sette Comuni devono coincidere con l'archivio pubblicato.
    versilia_rows = [u for u in rows if u["tuscany"] and u["comune"] in VERSILIA]
    by_code: dict[str, dict] = {}
    for u in versilia_rows:
        code = VERSILIA[u["comune"]]
        acc = by_code.setdefault(code, {"electors": 0, "voters": 0})
        acc["electors"] += u["electors"]
        acc["voters"] += u["voters"]
    for town in event["municipalities"]:
        got = by_code.get(town["code"])
        want = {"electors": town["electors"], "voters": town["voters"]}
        if got != want:
            raise TurnoutBenchmarkError(f"{event['id']} q{question}: {town['name']} {got} ≠ archivio {want}")
    tuscany = [u for u in rows if u["tuscany"]]
    record = {
        "id": event["id"],
        "date": event["date"],
        "questionId": question if kind == "referendum" else None,
        "tuscany": totals(tuscany) | {"units": len(tuscany)},
        "italy": None if kind == "regionali" else totals(rows) | {"units": len(rows)},
        "versiliaCheck": "7/7",
        "unitsWithoutElectors": skipped,
    }
    return record


def apply_benchmark(key: str, metric: dict, snapshot: dict, path: str) -> None:
    """Toscana/Italia dell'ultima consultazione sovracomunale, la stessa dei valori comunali pubblicati."""
    event = next((e for e in snapshot["events"] if e["id"] == LATEST_EVENT), None)
    if event is None or event["italy"] is None:
        raise TurnoutBenchmarkError(f"consultazione {LATEST_EVENT} assente dal confronto")
    if str(metric["meta"]["year"]) != event["date"][:4] or "22–23 marzo 2026" not in metric["aggregate"]["label"]:
        raise TurnoutBenchmarkError("indicatore non riferito alla consultazione del confronto")
    pct = lambda v: f"{v:.1f}".replace(".", ",")
    metric["meta"]["benchmark"] = {
        "year": event["date"][:4], "tuscany": event["tuscany"]["turnout"], "italy": event["italy"]["turnout"],
        "source": "Ministero dell'Interno — DAIT / Eligendo, open data", "url": snapshot["sources"]["referendum-20260322"]["url"],
        "sourceSnapshot": path,
        "note": (f"Referendum costituzionale del 22–23 marzo 2026: Toscana {pct(event['tuscany']['turnout'])}%, Italia "
                 f"{pct(event['italy']['turnout'])}% (votanti / elettori di tutti i Comuni del territorio; Italia senza il voto "
                 "all'estero). Stessa regola dei sette Comuni."),
    }


def zip_name(kind: str, date: str) -> str:
    return ("Europee" if kind == "europee" and date == "20240609" else kind) + f"-{date}.zip"


def download(kind: str, date: str, target: Path) -> Path:
    path = target / f"{kind}-{date}.zip"
    if not path.exists():
        url = f"{BASE_URL}/{kind}/{zip_name(kind, date)}"
        request = urllib.request.Request(url, headers={"User-Agent": "osservatorio-versilia"})
        with urllib.request.urlopen(request, timeout=600) as response:
            path.write_bytes(response.read())
    return path


def build(archive: dict, zips: Path, fetch: bool = False) -> dict:
    events, sources = [], {}
    for family, kind in FAMILY_TYPE.items():
        for event in archive["families"][family]["events"]:
            path = download(kind, event["date"], zips) if fetch else zips / f"{kind}-{event['date']}.zip"
            if not path.exists():
                raise TurnoutBenchmarkError(f"archivio mancante: {path}")
            sources[f"{kind}-{event['date']}"] = {
                "url": f"{BASE_URL}/{kind}/{zip_name(kind, event['date'])}",
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
            with zipfile.ZipFile(path) as zf:
                try:
                    record = event_benchmark(kind, event, zf)
                except (TurnoutBenchmarkError, KeyError, ValueError) as error:
                    raise TurnoutBenchmarkError(f"{event['id']} q{event.get('questionId')}: {error!r}") from error
            record["family"] = family
            events.append(record)
    return {
        "schemaVersion": 1,
        "createdAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "source": "Ministero dell'Interno — DAIT / Eligendo, open data per consultazione",
        "method": (
            "Somma di elettori e votanti delle unità territoriali (Comune, o collegio e Comune) del file "
            "degli scrutini; una riga per unità. Italia = territorio nazionale senza circoscrizione Estero "
            "(per la Camera, Valle d'Aosta dal file del collegio uninominale). Toscana = Comuni toscani; "
            "per la Camera fino al 1992 le tre circoscrizioni toscane. I sette Comuni riproducono "
            "l'archivio pubblicato."
        ),
        "scope": "Consultazioni sovracomunali; Regionali solo Toscana; Comunali senza confronto.",
        "sources": sources,
        "events": events,
        "qualityGate": {"status": "PASS", "events": len(events), "versiliaReproduced": len(events)},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--zips", type=Path, required=True)
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--fetch", action="store_true", help="scarica gli archivi mancanti")
    args = parser.parse_args()
    args.zips.mkdir(parents=True, exist_ok=True)
    try:
        snapshot = build(load_archive(args.archive), args.zips, fetch=args.fetch)
    except TurnoutBenchmarkError as error:
        print(f"ERRORE: {error}", file=sys.stderr)
        return 1
    args.output.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{args.output}: {len(snapshot['events'])} consultazioni")
    return 0


if __name__ == "__main__":
    sys.exit(main())
