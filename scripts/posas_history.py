#!/usr/bin/env python3
"""Serie della distribuzione per fasce d'età nei sette Comuni (1° gennaio 2019–2026) dai file Istat POSAS.

Stessa regola del valore pubblicato (`a3-istat-demography-benchmark-2026.json`, `aggregate_posas`): residenti
per singola età del file comunale «Popolazione residente per età e sesso al 1° gennaio», otto fasce, quota sul
totale; la riga Età=999 serve solo da controllo del totale. Un file per anno (`POSAS_{anno}_it_Comuni.zip`).
Lo snapshot registra anche i residenti di Toscana e Italia di ogni anno (denominatori di altri confronti).
Controllo: il 2026 coincide, Comune per Comune e fascia per fascia, con i conteggi pubblicati.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import math
import re
import zipfile
from typing import Any, Callable

FILE = "https://demo.istat.it/data/posas/POSAS_{year}_it_Comuni.zip"
SNAPSHOT = "data/source-snapshots/istat-posas-eta-serie.json"
METRIC = "ageDistribution"
TOWNS = ("046005", "046013", "046018", "046024", "046028", "046030", "046033")
TUSCANY = {"045", "046", "047", "048", "049", "050", "051", "052", "053", "100"}
BANDS = ("0-14", "15-19", "20-34", "35-49", "50-64", "65-79", "80-84", "85+")
YEARS = tuple(range(2019, 2027))


class PosasError(RuntimeError):
    pass


def norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower().replace("à", "a"))


def band(age: int) -> str:
    for limit, name in ((14, "0-14"), (19, "15-19"), (34, "20-34"), (49, "35-49"), (64, "50-64"), (79, "65-79"), (84, "80-84")):
        if age <= limit:
            return name
    return "85+"


def read(raw: bytes) -> tuple[str, list[str], list[list[str]]]:
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = [n for n in archive.namelist() if n.lower().endswith((".csv", ".txt"))]
        if len(names) != 1:
            raise PosasError(f"archivio inatteso: {names}")
        text = archive.read(names[0]).decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    if len(rows) < 3:
        raise PosasError("CSV troppo corto")
    return rows[0][0].strip(), [c.strip() for c in rows[1]], rows[2:]


def pick(headers: list[str], required: tuple[str, ...], reject: tuple[str, ...] = ()) -> int:
    hits = [i for i, h in enumerate(headers) if all(t in norm(h) for t in required) and not any(t in norm(h) for t in reject)]
    if len(hits) != 1:
        raise PosasError(f"colonna non univoca {required}: {[headers[i] for i in hits]}")
    return hits[0]


def number(value: str) -> int:
    text = str(value or "").strip().replace(".", "")
    if not re.fullmatch(r"\d+", text):
        raise PosasError(f"valore non numerico: {value!r}")
    return int(text)


def aggregate(raw: bytes) -> tuple[str, dict[str, dict[str, Any]]]:
    """Per i 7 Comuni: conteggi per fascia e totale; per Toscana e Italia: residenti totali."""
    title, headers, rows = read(raw)
    code_i = pick(headers, ("codice comune",))
    age_i = pick(headers, ("eta",))
    men_i, women_i = pick(headers, ("totale", "maschi")), pick(headers, ("totale", "femmine"))
    plain = [i for i, h in enumerate(headers) if "totale" in norm(h) and "maschi" not in norm(h) and "femmine" not in norm(h)]
    if len(plain) > 1:
        raise PosasError(f"colonna del totale non univoca: {[headers[i] for i in plain]}")
    total_i = plain[0] if plain else None  # nei file più vecchi solo maschi e femmine: totale = somma
    towns = {c: {"bands": dict.fromkeys(BANDS, 0), "total": 0, "check": 0} for c in TOWNS}
    scopes = {"tuscany": {"total": 0, "check": 0}, "italy": {"total": 0, "check": 0}}
    provinces: dict[str, dict[str, Any]] = {}
    width = max(i for i in (code_i, age_i, men_i, women_i, total_i) if i is not None)
    for row in rows:
        if len(row) <= width:
            # righe di nota in fondo al file: ammesse solo se non hanno l'aspetto di una riga comunale
            if row and re.fullmatch(r"\d{4,6}", (row[0] or "").strip()):
                raise PosasError(f"riga comunale troncata: {row}")
            continue
        if not row[code_i].strip():
            continue
        code = re.sub(r"\D", "", row[code_i]).zfill(6)[-6:]
        age_text = re.search(r"\d+", row[age_i] or "")
        if age_text is None:
            continue
        age = int(age_text.group())
        value = number(row[total_i]) if total_i is not None else number(row[men_i]) + number(row[women_i])
        if value != number(row[men_i]) + number(row[women_i]):
            raise PosasError(f"{code}/{age}: totale ≠ maschi + femmine")
        if age != 999 and not 0 <= age <= 120:
            raise PosasError(f"età inattesa: {age}")
        province = provinces.setdefault(code[:3], {"total": 0, "check": 0, "municipalities": set()})
        province["municipalities"].add(code)
        targets = [scopes["italy"], province] + ([scopes["tuscany"]] if code[:3] in TUSCANY else [])
        if code in towns:
            targets.append(towns[code])
        for target in targets:
            target["check" if age == 999 else "total"] += value
        if code in towns and age != 999:
            towns[code]["bands"][band(age)] += value
    for name, entry in list(towns.items()) + list(scopes.items()) + list(provinces.items()):
        if entry["total"] <= 0 or entry["total"] != entry["check"]:
            raise PosasError(f"{name}: somma delle età {entry['total']} ≠ riga Età=999 {entry['check']}")
        entry.pop("check")
    for entry in provinces.values():
        entry["municipalities"] = len(entry["municipalities"])
    scopes["tuscany"]["municipalities"] = sum(v["municipalities"] for k, v in provinces.items() if k in TUSCANY)
    scopes["italy"]["municipalities"] = sum(v["municipalities"] for v in provinces.values())
    return title, {**towns, **scopes, "provinces": dict(sorted(provinces.items()))}


def build_snapshot(fetch: Callable[[str], bytes], published: dict[str, dict[str, int]]) -> dict[str, Any]:
    """`published`: codice → conteggi per fascia pubblicati al 1° gennaio 2026."""
    files, counts, totals, provinces = {}, {c: {} for c in TOWNS}, {"tuscany": {}, "italy": {}}, {}
    for year in YEARS:
        url = FILE.format(year=year)
        raw = fetch(url)
        title, data = aggregate(raw)
        files[str(year)] = {"url": url, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "title": title}
        for code in TOWNS:
            counts[code][str(year)] = [data[code]["bands"][b] for b in BANDS]
        for scope in totals:
            totals[scope][str(year)] = data[scope]["total"]
        provinces[str(year)] = data["provinces"]
        files[str(year)]["municipalities"] = {scope: data[scope]["municipalities"] for scope in totals}
    for code, bands in published.items():
        if counts[code]["2026"] != [bands[b] for b in BANDS]:
            raise PosasError(f"{code} 2026: {counts[code]['2026']} ≠ pubblicato {bands}")
    return {
        "schemaVersion": 1, "version": "istat-posas-eta-serie-2019-2026-v1", "retrieved": dt.date.today().isoformat(),
        "publisher": "Istat — popolazione residente per età e sesso al 1° gennaio (POSAS)", "sourceUrl": "https://demo.istat.it/",
        "rule": "Residenti per singola età del file comunale POSAS sommati nelle otto fasce pubblicate; quota sul totale; Età=999 solo controllo.",
        "years": list(YEARS), "bands": list(BANDS), "files": files, "counts": counts, "residents": totals, "provinces": provinces,
        "qualityGate": {"status": "PASS", "note": "1° gennaio 2026 identico ai conteggi pubblicati per i 7 Comuni e le 8 fasce."},
    }


def published_counts(metric: dict[str, Any]) -> dict[str, dict[str, int]]:
    out = {}
    for row in metric["rows"]:
        labels = [p["selectorLabel"].replace("–", "-") for p in row["parts"]]
        if labels != list(BANDS):
            raise PosasError(f"{row['town']}: fasce pubblicate {labels}")
        out[row["code"]] = {b: int(p["count"]) for b, p in zip(BANDS, row["parts"])}
    return out


def apply(metrics: dict[str, dict[str, Any]], snapshot: dict[str, Any], path: str) -> None:
    """Una serie per fascia (`componentSeries` part-0…7); `series` = fascia del valore principale."""
    metric = metrics[METRIC]
    years = snapshot["years"]
    if str(years[-1]) != str(metric["meta"]["year"]) or snapshot["bands"] != list(BANDS):
        raise PosasError("serie non allineata all'anno o alle fasce pubblicate")
    for row in metric["rows"]:
        shares = []
        for year in years:
            counts = snapshot["counts"][row["code"]][str(year)]
            shares.append([n / sum(counts) * 100 for n in counts])
        for g, part in enumerate(row["parts"]):
            if not math.isclose(shares[-1][g], part["value"], rel_tol=0, abs_tol=1e-9) or snapshot["counts"][row["code"]][str(years[-1])][g] != part["count"]:
                raise PosasError(f"{row['town']} {part['label']}: serie {shares[-1][g]} ≠ valore {part['value']}")
        row["componentSeries"] = {f"part-{g}": {"years": list(years), "values": [s[g] for s in shares]} for g in range(len(BANDS))}
        main = [g for g, part in enumerate(row["parts"]) if math.isclose(part["value"], row["value"], rel_tol=0, abs_tol=1e-12)]
        if len(main) != 1:
            raise PosasError(f"{row['town']}: fascia del valore principale non univoca")
        row["series"] = dict(row["componentSeries"][f"part-{main[0]}"])
    metric["meta"].setdefault("sourceMeta", {})["historySnapshot"] = path
    metric["meta"]["historyShareOf"] = "residenti"
    metric["method"]["historyNote"] = (f"Serie {years[0]}–{years[-1]} dai file Istat POSAS di ciascun anno (residenti al 1° gennaio), "
                                       "stesse otto fasce e stessa regola.")
