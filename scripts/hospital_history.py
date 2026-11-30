#!/usr/bin/env python3
"""Strutture ospedaliere e posti letto: serie 2010–2023 e confronto Toscana/Italia (Ministero della Salute).

Fonte: open data «Posti letto per stabilimento ospedaliero e disciplina» (un file 2010–2019, poi uno per anno).
Regola (decisione di Ema, 29/11/2026: anno di riferimento 2023, ultimo anno dei file, e residenti al 1° gennaio
dell'anno successivo):
- strutture = stabilimenti distinti (codice struttura + subcodice) con almeno una riga nel Comune;
- posti letto = somma di «Totale posti letto» delle righe del Comune; ogni 10.000 residenti al 1° gennaio
  dell'anno successivo (POSAS per Toscana e Italia, serie della popolazione pubblicata per i Comuni).
Controlli: il 2023 ricostruito coincide con i posti letto pubblicati, ricavati da valore normalizzato × residenti
al 1° gennaio 2026 (la regola precedente), e con il numero di strutture pubblicato.
Valore assoluto del confronto: media delle strutture per Comune (come la media dei 7 Comuni).
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
from typing import Any, Callable

DATASET = "https://www.dati.salute.gov.it/it/dataset/"
FILES = {
    "2010-2019": "https://www.dati.salute.gov.it/sites/default/files/imported/C_17_dataset_96_0_upFile.csv",
    "2020": "https://www.dati.salute.gov.it/sites/default/files/imported/C_17_dataset_115_0_upFile.csv",
    "2021": "https://www.dati.salute.gov.it/sites/default/files/imported/C_17_dataset_153_0_upFile.csv",
    "2022": "https://www.dati.salute.gov.it/sites/default/files/2024-12/Posti%20letto%20per%20stabilimento%20ospedaliero%20e%20disciplina_2022.csv",
    "2023": "https://www.dati.salute.gov.it/sites/default/files/2025-07/Posti%20letto%20per%20stabilimento%20ospedaliero%20e%20disciplina_2023_0.csv",
}
SNAPSHOT = "data/source-snapshots/salute-posti-letto-serie.json"
METRIC = "hospitals"
TOWNS = ("046005", "046013", "046018", "046024", "046028", "046030", "046033")
YEARS = tuple(range(2010, 2024))
FIELDS = ("Anno", "Descrizione Regione", "Codice struttura", "Subcodice", "Codice Comune", "Totale posti letto")


class HospitalError(RuntimeError):
    pass


def rows(raw: bytes) -> list[dict[str, str]]:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise HospitalError("codifica non riconosciuta")
    if "<html" in text[:500].lower():
        raise HospitalError("risposta HTML invece del CSV")
    reader = csv.DictReader(io.StringIO(text), delimiter=";")
    if not set(FIELDS) <= set(reader.fieldnames or []):
        raise HospitalError(f"intestazioni attese assenti: {sorted(set(FIELDS) - set(reader.fieldnames or []))}")
    return [{f: str(r[f] or "").strip() for f in FIELDS} for r in reader]


def aggregate(all_rows: list[dict[str, str]]) -> dict[int, dict[str, Any]]:
    out: dict[int, dict[str, Any]] = {}
    for r in all_rows:
        year = int(r["Anno"])
        beds = int(r["Totale posti letto"] or 0)
        key = (r["Codice struttura"], r["Subcodice"])
        entry = out.setdefault(year, {"towns": {c: [0, set()] for c in TOWNS}, "tuscany": [0, set()], "italy": [0, set()]})
        scopes = [entry["italy"]] + ([entry["tuscany"]] if r["Descrizione Regione"].upper() == "TOSCANA" else [])
        code = r["Codice Comune"].zfill(6)
        if code in entry["towns"]:
            scopes.append(entry["towns"][code])
        for scope in scopes:
            scope[0] += beds
            scope[1].add(key)
    return {y: {"towns": {c: {"beds": v[0], "facilities": len(v[1])} for c, v in e["towns"].items()},
                **{s: {"beds": e[s][0], "facilities": len(e[s][1])} for s in ("tuscany", "italy")}} for y, e in out.items()}


def build_snapshot(fetch: Callable[[str], bytes], published: dict[str, dict[str, Any]], posas: dict[str, Any]) -> dict[str, Any]:
    """`published`: codice → {facilities, beds} pubblicati (posti letto = normalizzato × residenti 1/1/2026)."""
    files, all_rows = {}, []
    for label, url in FILES.items():
        raw = fetch(url)
        files[label] = {"url": url, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
        all_rows += rows(raw)
    data = aggregate(all_rows)
    if sorted(data) != list(YEARS):
        raise HospitalError(f"anni nei file: {sorted(data)}")
    for code, pub in published.items():
        got = data[2023]["towns"][code]
        if got != pub:
            raise HospitalError(f"{code} 2023: {got} ≠ pubblicato {pub}")
    provinces = posas["provinces"]["2024"]
    municipalities = {"tuscany": posas["files"]["2024"]["municipalities"]["tuscany"], "italy": posas["files"]["2024"]["municipalities"]["italy"]}
    residents = {s: posas["residents"][s]["2024"] for s in ("tuscany", "italy")}
    if sum(v["total"] for v in provinces.values()) != residents["italy"]:
        raise HospitalError("residenti POSAS per provincia diversi dal totale Italia")
    benchmark = {s: {**data[2023][s], "municipalities": municipalities[s], "residents": residents[s],
                     "meanFacilitiesPerMunicipality": data[2023][s]["facilities"] / municipalities[s],
                     "bedsPer10000": data[2023][s]["beds"] / residents[s] * 10000} for s in ("tuscany", "italy")}
    return {
        "schemaVersion": 1, "version": "salute-posti-letto-serie-2010-2023-v1", "retrieved": dt.date.today().isoformat(),
        "publisher": "Ministero della Salute — Posti letto per stabilimento ospedaliero e disciplina", "sourceUrl": DATASET,
        "rule": ("Stabilimenti distinti (codice struttura + subcodice) e somma del totale posti letto delle righe del Comune; "
                 "posti letto ogni 10.000 residenti al 1° gennaio dell'anno successivo."),
        "years": list(YEARS), "files": files,
        "towns": {c: {str(y): data[y]["towns"][c] for y in YEARS} for c in TOWNS},
        "scopes": {s: {str(y): data[y][s] for y in YEARS} for s in ("tuscany", "italy")},
        "benchmark": {"year": "2023", "populationReference": "2024-01-01", "populationSnapshot": "data/source-snapshots/istat-posas-eta-serie.json", **benchmark},
        "qualityGate": {"status": "PASS", "note": "2023 identico alle strutture e ai posti letto pubblicati per i 7 Comuni."},
    }


def published(metric: dict[str, Any], population_2026: dict[str, int]) -> dict[str, dict[str, int]]:
    """Strutture e posti letto pubblicati con la regola precedente (posti = normalizzato × residenti 1/1/2026 / 10.000)."""
    out = {}
    for row in metric["rows"]:
        beds = row["normalized"]["value"] * population_2026[row["code"]] / 10000
        if abs(beds - round(beds)) > 1e-6:
            raise HospitalError(f"{row['town']}: posti letto pubblicati non interi ({beds})")
        out[row["code"]] = {"beds": round(beds), "facilities": int(row["value"])}
    return out


def publish(metrics: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    """Catalogo sorgente: anno 2023 e posti letto ogni 10.000 residenti al 1° gennaio 2024 (decisione di Ema, 29/11/2026)."""
    metric = metrics[METRIC]
    residents = {r["code"]: dict(zip((int(y) for y in r["series"]["years"]), r["series"]["values"])) for r in metrics["population"]["rows"]}
    beds_total = pop_total = 0
    for row in metric["rows"]:
        town = snapshot["towns"][row["code"]]["2023"]
        pop = residents[row["code"]][2024]
        row.update(value=town["facilities"], formatted=str(town["facilities"]), benchmarkValue=town["facilities"])
        row["normalized"]["value"] = town["beds"] / pop * 10000
        row["beds"], row["residentPopulation"], row["populationReference"] = town["beds"], pop, "2024-01-01"
        beds_total += town["beds"]
        pop_total += pop
    metric["meta"].update(year="2023", source="Ministero della Salute — posti letto per stabilimento ospedaliero")
    metric["sourceUrl"] = "https://www.dati.salute.gov.it/it/dataset/posti-letto-stabilimento-ospedaliero-e-disciplina-2023/"
    metric["aggregate"]["value"] = sum(r["value"] for r in metric["rows"])
    metric["normalizedAggregate"]["value"] = beds_total / pop_total * 10000
    metric["method"].update(
        type="Elaborazione Osservatorio su open data del Ministero della Salute",
        formula=("Stabilimenti ospedalieri distinti con sede nel Comune (codice struttura + subcodice); posti letto totali "
                 "(degenza ordinaria, a pagamento, day hospital e day surgery) ogni 10.000 residenti al 1° gennaio 2024."),
        caveat=("Anno 2023, l'ultimo dei file ministeriali. Presenza fisica di stabilimenti e posti letto nel Comune: non misura "
                "accessibilità, bacino servito o qualità delle cure; un Comune senza stabilimenti non è privo di servizi sanitari."),
        coverage="7/7", sourceSnapshot=path)


def apply(metrics: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    """Serie del numero di stabilimenti (valore principale), 2010–2023."""
    metric = metrics[METRIC]
    if str(metric["meta"]["year"]) != "2023":
        raise HospitalError("anno pubblicato diverso dal 2023")
    for row in metric["rows"]:
        values = [snapshot["towns"][row["code"]][str(y)]["facilities"] for y in YEARS]
        if values[-1] != row["value"]:
            raise HospitalError(f"{row['town']}: serie {values[-1]} ≠ valore {row['value']}")
        row["series"] = {"years": list(YEARS), "values": values}
    metric["meta"].setdefault("sourceMeta", {})["historySnapshot"] = path
    metric["method"]["historyNote"] = "Serie 2010–2023 dai file ministeriali dei posti letto per stabilimento, stessa regola."


METRICS = (METRIC,)
BENCHMARK = SNAPSHOT  # il confronto è nello stesso snapshot (anno 2023)


def _it(n: int) -> str:
    """Intero con il punto delle migliaia."""
    return f"{n:,}".replace(",", ".")


def apply_benchmark(key: str, metric: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    b = snapshot["benchmark"]
    if b["year"] != str(metric["meta"]["year"]):
        raise HospitalError("confronto di un altro anno")
    t, i = b["tuscany"], b["italy"]
    metric["meta"]["benchmark"] = {
        # solo ogni 10.000 residenti: la lettura assoluta della Versilia è la somma dei 7 Comuni, non confrontabile
        "year": "2023", "tuscany": None, "italy": None,
        "normalized": {"tuscany": t["bedsPer10000"], "italy": i["bedsPer10000"]},
        "source": "Ministero della Salute — stessi file dei Comuni; Istat POSAS", "url": snapshot["sourceUrl"], "sourceSnapshot": path,
        "note": (f"Stessi file e stessa regola dei Comuni, anno 2023: posti letto ogni 10.000 residenti al 1° gennaio 2024, "
                 f"Toscana {_it(t['beds'])} / {_it(t['residents'])}, Italia {_it(i['beds'])} / {_it(i['residents'])}. Nessun confronto sul numero "
                 "di stabilimenti: la Versilia è la somma di sette Comuni."),
    }
