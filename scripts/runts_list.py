#!/usr/bin/env python3
"""Elenco nazionale RUNTS degli enti iscritti (Excel) → snapshot dei 7 Comuni con confronto Toscana/Italia.

Decisione di Ema (29/11/2026): l'indicatore si ripubblica alla data dell'elenco scaricato, con Toscana e Italia
dallo stesso file. Stessa regola del valore pubblicato (`runts-public-2026-10-11.json`): codici fiscali univoci,
sede legale attuale (Comune e Provincia), tutte le sezioni; residenti Istat al 1° gennaio dell'anno pubblicato.
Uso: `python scripts/runts_list.py [--file AAAAMMGG_iscritti_v1.1.xlsx]` (il portale risponde anche dal container).
Il file si ottiene dal pulsante «Scarica» della riga «Enti iscritti (formato Excel)» della pagina Lista enti.
Lo snapshot non conserva i dati delle persone (legali rappresentanti): solo conteggi e impronta del file.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import http.cookiejar
import io
import re
import urllib.parse
import urllib.request
from collections import Counter
from typing import Any

PAGE = "https://servizi.lavoro.gov.it/runts/it-it/Lista-enti"
ROW = "Enti iscritti (formato Excel)"
TUSCANY = ("AR", "FI", "GR", "LI", "LU", "MS", "PI", "PO", "PT", "SI")
TOWNS = {"046005": "CAMAIORE", "046013": "FORTE DEI MARMI", "046018": "MASSAROSA", "046024": "PIETRASANTA",
         "046028": "SERAVEZZA", "046030": "STAZZEMA", "046033": "VIAREGGIO"}
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}


class RuntsError(RuntimeError):
    pass


def download() -> tuple[bytes, str]:
    """Il file e il suo nome (con la data dell'elenco, AAAAMMGG_iscritti_…xlsx)."""
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    page = opener.open(urllib.request.Request(PAGE, headers=UA), timeout=60).read().decode("utf-8", "replace")
    rows = [r for r in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S) if ROW in r]
    if len(rows) != 1:
        raise RuntsError(f"riga «{ROW}» non univoca nella pagina")
    button = re.search(r'name="([^"]*btnScaricaDoc)"', rows[0])
    form = {}
    for match in re.finditer(r"<input([^>]*)>", page):
        attrs = match.group(1)
        name, value, kind = (re.search(rf'{a}="([^"]*)"', attrs) for a in ("name", "value", "type"))
        if name and kind and kind.group(1) == "hidden":
            form[name.group(1)] = html.unescape(value.group(1) if value else "")
    form[button.group(1)] = "Scarica"
    response = opener.open(urllib.request.Request(PAGE, data=urllib.parse.urlencode(form).encode(),
                                                  headers={**UA, "Referer": PAGE, "Content-Type": "application/x-www-form-urlencoded"}), timeout=600)
    name = re.search(r'filename="?([^";]+)', response.headers.get("Content-Disposition", ""))
    if not name:
        raise RuntsError("nome del file assente nella risposta")
    return response.read(), name.group(1)


def count(xlsx: bytes) -> dict[str, Any]:
    import openpyxl

    sheet = openpyxl.load_workbook(io.BytesIO(xlsx), read_only=True).worksheets[0]
    rows = sheet.iter_rows(values_only=True)
    head = [str(h or "").split("\n")[0].strip().lower() for h in next(rows)]
    index = {name: head.index(name) for name in ("codice fiscale", "comune sede legale", "provincia sede legale")}
    seats: dict[str, tuple[str, str]] = {}
    for row in rows:
        if not row or not row[index["codice fiscale"]]:
            continue
        cf = str(row[index["codice fiscale"]]).strip().upper()
        seat = (str(row[index["comune sede legale"]] or "").strip().upper(), str(row[index["provincia sede legale"]] or "").strip().upper())
        if cf in seats and seats[cf] != seat:
            raise RuntsError(f"codice fiscale con due sedi legali: {cf}")
        seats[cf] = seat
    if any(len(p) != 2 for _, p in seats.values()):
        raise RuntsError("provincia della sede legale non in sigla")
    provinces = Counter(p for _, p in seats.values())
    towns = {code: sum(1 for t, p in seats.values() if p == "LU" and t == name) for code, name in TOWNS.items()}
    return {"towns": towns, "tuscany": sum(provinces[p] for p in TUSCANY), "italy": len(seats), "provinces": dict(sorted(provinces.items()))}


def snapshot(xlsx: bytes, filename: str, population: dict[str, int], population_year: str, residents: dict[str, int], names: dict[str, str]) -> dict[str, Any]:
    match = re.match(r"(\d{8})_iscritti", filename)
    if not match:
        raise RuntsError(f"data dell'elenco non leggibile dal nome del file: {filename}")
    reference = dt.datetime.strptime(match.group(1), "%Y%m%d").date().isoformat()
    counted = count(xlsx)
    rows = [{"town": names[c], "code": c, "count": n, "population": population[c], "populationReference": f"{population_year}-01-01",
             "per1000": n / population[c] * 1000} for c, n in counted["towns"].items()]
    return {
        "schemaVersion": 1, "status": "validated_for_publication", "referenceDate": reference, "sourceUrl": PAGE,
        "sourceFile": filename, "sourceSha256": hashlib.sha256(xlsx).hexdigest(), "sourceBytes": len(xlsx),
        "sourcePublicationDate": reference,
        "method": "Unique fiscal codes; current legal municipality and province LU; all registered sections",
        "rows": rows, "versilia": {"count": sum(r["count"] for r in rows), "population": sum(r["population"] for r in rows)},
        "benchmarks": {scope: {"count": counted[scope], "population": residents[scope], "populationReference": f"{population_year}-01-01",
                               "per1000": counted[scope] / residents[scope] * 1000} for scope in ("tuscany", "italy")},
        "provinces": counted["provinces"],
        "limitations": ["Current geography cannot reconstruct past legal-seat transfers.",
                        "No historical trend: the register list is a current stock.",
                        "Population reference differs from register snapshot and remains explicit."],
        "replayScope": "Aggregate counts from the official Excel; personal records not versioned.",
        "decision": "Ema, 29/11/2026: ripubblicare alla data dell'elenco con Toscana e Italia dallo stesso file.",
    }


def main() -> None:
    import argparse
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", type=Path, help="Excel già scaricato (nome originale AAAAMMGG_iscritti_…xlsx)")
    args = parser.parse_args()
    if args.file:
        xlsx, filename = args.file.read_bytes(), args.file.name
    else:
        xlsx, filename = download()
    data = json.loads((root / "data/site-data.json").read_text(encoding="utf-8"))
    pop = data["metrics"]["population"]
    population = {r["code"]: r["value"] for r in pop["rows"]}
    names = {t["code"]: t["name"] for t in data["towns"]}
    year = str(pop["meta"]["year"])
    posas = json.loads((root / "data/source-snapshots/istat-posas-eta-serie.json").read_text(encoding="utf-8"))
    residents = {scope: posas["residents"][scope][year] for scope in ("tuscany", "italy")}
    snap = snapshot(xlsx, filename, population, year, residents, names)
    snap["populationSnapshot"] = "data/source-snapshots/istat-posas-eta-serie.json"
    out = root / f"data/source-snapshots/runts-public-{snap['referenceDate']}.json"
    out.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(out.name, snap["versilia"], {k: round(v["per1000"], 4) for k, v in snap["benchmarks"].items()})


if __name__ == "__main__":
    main()
