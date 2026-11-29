#!/usr/bin/env python3
"""Serie delle RSA accreditate nei sette Comuni (31 dicembre 2022–2025).

Stessa regola del valore pubblicato (`a3-toscana-rsa-accredited-benchmark-2025.json`): righe della tipologia
«RSA - Residenza Sanitaria Assistenziale» dell'elenco regionale delle strutture del sistema sociale integrato
accreditate (l.r. 82/2009), una struttura per coppia Comune e denominazione. La Regione pubblica un elenco per
anno nella stessa pagina (dal 31/12/2022). Le tabelle si leggono con pdfplumber (solo in acquisizione).
Controlli:
- l'elenco al 31/12/2025 letto da qui coincide riga per riga con i record congelati dello snapshot pubblicato
  (stessa impronta), quindi lo stesso lettore vale per gli anni precedenti;
- il 2025 coincide, Comune per Comune, con i conteggi pubblicati.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import re
from collections import Counter
from typing import Any, Callable

PAGE = "https://www.regione.toscana.it/-/elenco-strutture-del-sistema-sociale-integrato-accreditate"
BASE = "https://www.regione.toscana.it"
SNAPSHOT = "data/source-snapshots/toscana-rsa-accreditate-serie.json"
PUBLISHED = "data/source-snapshots/a3-toscana-rsa-accredited-benchmark-2025.json"
METRIC = "accreditedRsaCount"
KIND = "RSA - Residenza Sanitaria Assistenziale"
TOWNS = {"046005": "Camaiore", "046013": "Forte dei Marmi", "046018": "Massarosa", "046024": "Pietrasanta",
         "046028": "Seravezza", "046030": "Stazzema", "046033": "Viareggio"}
YEARS = (2022, 2023, 2024, 2025)


class RsaHistoryError(RuntimeError):
    pass


def digest(records: list[list[Any]]) -> str:
    return hashlib.sha256(json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def links(page: bytes) -> dict[int, str]:
    """Un elenco per anno (31 dicembre) nella pagina regionale."""
    found: dict[int, set[str]] = {}
    for href in re.findall(r'href="([^"]*documents[^"]*)"', page.decode("utf-8", "replace")):
        match = re.search(r"31[^0-9]{1,12}dicembre[^0-9]{1,12}(20\d\d)", href.replace("%20", " "), re.I)
        if match:
            found.setdefault(int(match.group(1)), set()).add(href if href.startswith("http") else BASE + href)
    if any(len(v) != 1 for v in found.values()):
        raise RsaHistoryError(f"elenco non univoco per anno: {found}")
    return {year: next(iter(v)) for year, v in found.items()}


def read_rows(pdf: bytes) -> list[list[Any]]:
    """Righe RSA come nello snapshot congelato: Comune, tipologia, denominazione, impresa, data, pagina."""
    import pdfplumber

    if not pdf.startswith(b"%PDF"):
        raise RsaHistoryError("risposta non PDF")
    out: list[list[Any]] = []
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        for number, page in enumerate(document.pages, 1):
            for table in page.extract_tables():
                for row in table:
                    if row and len(row) >= 5 and row[1] and row[1].replace("\n", " ").startswith("RSA - Residenza"):
                        cells = [(c or "").replace("\n", " ").strip() for c in row]
                        out.append([cells[0], cells[1], cells[2], cells[3] or None, cells[4], number])
    return out


def repair_dates(rows: list[list[Any]]) -> list[list[Any]]:
    """Nell'elenco 2022 una denominazione d'impresa lunga sconfina nella cella della data («A 18/03/2022»): resta
    la data finale, solo se ciò che la precede sono lettere. Le righe corrette sono registrate nello snapshot."""
    repaired = []
    for row in rows:
        match = re.fullmatch(r"([A-Za-zÀ-ÿ'. ]*?)\s*(\d\d/\d\d/\d{4})", row[4])
        if not match:
            raise RsaHistoryError(f"data di accreditamento non leggibile: {row}")
        if match.group(1):
            repaired.append(list(row))
            row[4] = match.group(2)
    return repaired


def structures(rows: list[list[Any]], year: int) -> dict[tuple[str, str], list[Any]]:
    unique: dict[tuple[str, str], list[Any]] = {}
    for row in rows:
        if row[1] != KIND or not row[0] or not row[2]:
            raise RsaHistoryError(f"{year}: riga senza Comune, tipologia o denominazione: {row}")
        if dt.datetime.strptime(row[4], "%d/%m/%Y").date() > dt.date(year, 12, 31):
            raise RsaHistoryError(f"{year}: accreditamento successivo alla data dell'elenco: {row}")
        key = (row[0], row[2])
        if key in unique and unique[key][:5] != row[:5]:
            raise RsaHistoryError(f"{year}: struttura ripetuta con attributi diversi: {key}")
        unique[key] = row
    return unique


def build_snapshot(fetch: Callable[[str], bytes], frozen: dict[str, Any], published: dict[str, int]) -> dict[str, Any]:
    urls = links(fetch(PAGE))
    if set(YEARS) - set(urls):
        raise RsaHistoryError(f"elenchi mancanti nella pagina: {sorted(set(YEARS) - set(urls))}")
    lists: dict[str, Any] = {}
    counts: dict[str, list[int]] = {code: [] for code in TOWNS}
    for year in YEARS:
        pdf = fetch(urls[year])
        rows = read_rows(pdf)
        if year == 2025:
            if hashlib.sha256(pdf).hexdigest() != frozen["source"]["sha256"] or digest(rows) != frozen["recordsSha256"]:
                raise RsaHistoryError("2025: elenco o lettura diversi dallo snapshot pubblicato")
        native = digest(rows)
        repaired = repair_dates(rows)
        unique = structures(rows, year)
        per_town = Counter(town for town, _ in unique)
        for code, name in TOWNS.items():
            counts[code].append(per_town.get(name, 0))
        lists[str(year)] = {"url": urls[year], "sha256": hashlib.sha256(pdf).hexdigest(), "bytes": len(pdf),
                            "nativeRsaRows": len(rows), "uniqueStructures": len(unique),
                            "recordsSha256": native, "repairedDates": repaired,
                            "versilia": sorted(r[:5] for (town, _), r in unique.items() if town in TOWNS.values())}
    last = {code: values[-1] for code, values in counts.items()}
    if last != published:
        raise RsaHistoryError(f"2025 ricostruito {last} ≠ pubblicato {published}")
    return {
        "schemaVersion": 1, "version": "toscana-rsa-accreditate-serie-2022-2025-v1", "retrieved": dt.date.today().isoformat(),
        "publisher": "Regione Toscana — strutture del sistema sociale integrato accreditate", "sourceUrl": PAGE,
        "rule": "Tipologia «RSA - Residenza Sanitaria Assistenziale» dell'elenco al 31 dicembre; una struttura per Comune e denominazione.",
        "years": list(YEARS), "lists": lists, "counts": counts,
        "qualityGate": {"status": "PASS", "note": "elenco 2025 letto con impronta identica ai record pubblicati; 2025 identico ai conteggi dei 7 Comuni."},
    }


def published_counts(metric: dict[str, Any]) -> dict[str, int]:
    return {row["code"]: int(row["value"]) for row in metric["rows"]}


def apply(metrics: dict[str, dict[str, Any]], snapshot: dict[str, Any], path: str) -> None:
    metric = metrics[METRIC]
    years = snapshot["years"]
    if str(years[-1]) != str(metric["meta"]["year"]) or years != list(YEARS):
        raise RsaHistoryError("serie non allineata all'anno pubblicato")
    for row in metric["rows"]:
        values = snapshot["counts"][row["code"]]
        if values[-1] != row["value"]:
            raise RsaHistoryError(f"{row['town']}: serie {values[-1]} ≠ valore pubblicato {row['value']}")
        row["series"] = {"years": list(years), "values": list(values)}
    metric["meta"].setdefault("sourceMeta", {})["historySnapshot"] = path
    metric["method"]["historyNote"] = (f"Serie {years[0]}–{years[-1]} dagli elenchi regionali al 31 dicembre, stessa tipologia RSA "
                                       "e una struttura per Comune e denominazione.")
