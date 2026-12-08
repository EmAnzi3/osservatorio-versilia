#!/usr/bin/env python3
"""Lotto 13, agricoltura: confronto Toscana/Italia 2020 e secondo punto 2010 dell'informatizzazione.

`build()` (sui runner GitHub, flag `lotto13Agri`):
- 2020: per ciascuno dei cinque dataflow già usati per i Comuni scarica le righe dei sette Comuni, di ITE1 e di IT. Le
  regole di lettura non sono riscritte a mano: per ogni lettura si cercano, fra tutte le combinazioni di dimensioni dei
  cinque dataflow, quelle che riproducono esattamente numeratore e denominatore pubblicati per tutti e sette i Comuni
  (`data/source-snapshots/istat-agricoltura-ii-2020.json`). Toscana e Italia si leggono con la stessa combinazione; se
  combinazioni equivalenti sui Comuni danno valori diversi per Toscana o Italia, la lettura resta senza confronto.
- 2010: archivio Istat DICA_NOTGEN (membro con i soli codici), aziende (HO) informatizzate (HWC) su tutte le voci,
  tutte le altre dimensioni a totale; forma giuridica totale e proprietà collettive (X216), così da usare lo stesso
  universo del 2020 (aziende escluse le proprietà collettive). Riscontro: aziende italiane 2010 = 1.620.884 pubblicate.
- Regione Toscana, tavole del censimento 2010: ricerca di dati comunali sulle attività connesse.
Esiti: `data/source-snapshots/istat-agricoltura-ii-benchmark-2020.json`,
`data/source-snapshots/istat-agricoltura-2010-informatizzazione.json`, `data/source-probes/lotto13-regione-tavole.json`.

`apply()` (materializzazione): confronto per lettura (`meta.benchmark.byPart`) di «Diversificazione e modernizzazione»,
«Ricambio e conduzione» e, come quota sulla SAU localizzata (decisione di Ema, 7/12/2026), del profilo colture;
serie 2010–2020 dell'informatizzazione in `row.componentSeries`.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import re
import shutil
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "Mozilla/5.0 (compatible; OsservatorioVersilia-data-audit/1.0)"}
TOWNS = ("046005", "046013", "046018", "046024", "046028", "046030", "046033")
AREAS = ("ITE1", "IT")
SDMX = "https://esploradati.istat.it/SDMXWS/rest/data/"
FLOWS = {
    "age": ("DF_DCAT_CENSAGRIC2020_AGE", 3),
    "gainful": ("DCAT_CENSAGRIC2020_GAIN", 3),
    "informatization": ("DCAT_CENSAGRIC2020_AGE_INF", 4),
    "innovation": ("DF_DCAT_CENSAGRIC2020_INV_ALL", 3),
    "genderHolder": ("DF_DCAT_CENSAGRIC2020_LABCAT_ALL", 4),
}
PARTS = ("youngManagers", "femaleHolders", "connectedActivities", "informatization", "innovation")
SNAP_2020 = ROOT / "data/source-snapshots/istat-agricoltura-ii-2020.json"
OUT_BENCH = ROOT / "data/source-snapshots/istat-agricoltura-ii-benchmark-2020.json"
OUT_2010 = ROOT / "data/source-snapshots/istat-agricoltura-2010-informatizzazione.json"
OUT_RT = ROOT / "data/source-probes/lotto13-regione-tavole.json"
NOTGEN = "https://esploradati.istat.it/databrowser/DWL/censtatv5db/Agricoltura/DICA_NOTGEN-data.zip"
FARMS_IT_2010 = 1620884
RT_TAVOLE = ("http://www.regione.toscana.it/documents/10180/479267/"
             + urllib.parse.quote("Censimento agricoltura 2010 tavole dati") + "/0234a63a-2749-4537-8cef-e3e88f4d11ef")
SKIP = {"DATAFLOW", "FREQ", "REF_AREA", "TIME_PERIOD", "OBS_VALUE", "OBS_STATUS", "UNIT_MEAS", "UNIT_MULT", "BASE_PER"}


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _get(url: str, timeout: int = 300) -> bytes:
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


def _index(rows: list[dict[str, str]], flow: str) -> dict[tuple, dict[str, float]]:
    """{(flow, (dim, valore)...): {area: valore}} con le sole dimensioni (le note sono escluse)."""
    out: dict[tuple, dict[str, float]] = {}
    for r in rows:
        dims = tuple((k, v) for k, v in r.items() if k and k not in SKIP and not k.startswith("NOTE_"))
        value = (r.get("OBS_VALUE") or "").strip()
        if value:
            out.setdefault((flow, dims), {})[r["REF_AREA"]] = float(value)
    return out


def match_rules(index: dict[tuple, dict[str, float]], towns: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Per ogni lettura: combinazioni che riproducono numeratore e denominatore dei sette Comuni, e valori d'area."""
    result: dict[str, Any] = {}
    for part in PARTS:
        want = {role: {code: float(towns[code][part][role]) for code in TOWNS} for role in ("numerator", "denominator")}
        found: dict[str, list[dict[str, Any]]] = {}
        for role, target in want.items():
            found[role] = [{"key": [key[0], dict(key[1])], "areas": {a: values.get(a) for a in AREAS}}
                           for key, values in index.items() if all(values.get(c) == v for c, v in target.items())]
        entry: dict[str, Any] = {"candidates": found}
        areas: dict[str, Any] = {}
        for area in AREAS:
            nums = {c["areas"][area] for c in found["numerator"]}
            dens = {c["areas"][area] for c in found["denominator"]}
            if len(nums) == 1 and len(dens) == 1 and None not in nums and None not in dens:
                n, d = nums.pop(), dens.pop()
                areas[area] = {"numerator": n, "denominator": d, "value": n / d * 100}
        entry["areas"] = areas
        entry["status"] = "PASS" if len(areas) == 2 else "FAIL"
        result[part] = entry
    return result


def bench2020() -> dict[str, Any]:
    snap = json.loads(SNAP_2020.read_text(encoding="utf-8"))
    index: dict[tuple, dict[str, float]] = {}
    raw: dict[str, Any] = {}
    for label, (flow, dots) in FLOWS.items():
        key = "A." + "+".join((*TOWNS, *AREAS)) + "." * dots
        url = f"{SDMX}{flow}/{key}/IT1?format=csvfile"
        data = _get(url)
        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
        raw[label] = {"url": url, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "rows": len(rows)}
        index.update(_index(rows, label))
    return {"schemaVersion": 1, "createdAt": _now(), "source": "Istat — 7° Censimento generale dell'agricoltura 2020",
            "rule": "combinazione di dimensioni che riproduce numeratore e denominatore pubblicati per 7/7 Comuni",
            "requests": raw, "parts": match_rules(index, snap["towns"])}


def _split(line: str) -> list[str]:
    return [c.strip().strip('"') for c in line.rstrip("\r\n").split(";" if ";" in line else ",")]


def informatization2010() -> dict[str, Any]:
    tmp = Path(tempfile.mkdtemp(prefix="notgen"))
    keep = {*TOWNS, *AREAS, "ITE12"}
    values: dict[str, dict[str, float]] = {}
    try:
        archive = tmp / "a.zip"
        digest = hashlib.sha256()
        with urllib.request.urlopen(urllib.request.Request(NOTGEN, headers=UA), timeout=1800) as resp, archive.open("wb") as fh:
            while chunk := resp.read(1 << 20):
                digest.update(chunk)
                fh.write(chunk)
        with zipfile.ZipFile(archive) as z:
            member = next(n for n in z.namelist() if "SOLO CODICI" in n and n.endswith(".csv"))
            with z.open(member) as fh:
                for line in io.TextIOWrapper(fh, encoding="utf-8-sig", errors="replace"):
                    c = _split(line)
                    # ITTER107 TIPO_DATO5 DETT ZONA SAUA SAUT FORMGIUR CONDUZ POSSESSO NUMAZ NUMC INFORM DURATA TIME Value
                    if len(c) < 15 or c[0] not in keep or c[1] != "HO" or c[2] != "ALL" or c[13] != "2010":
                        continue
                    if c[3:6] != ["TOT", "TOT", "TOT"] or c[7] != "TOT" or c[8] != "ALL" or c[9:11] != ["TOT", "TOT"] or c[12] != "TOTAL":
                        continue
                    if c[6] in ("TOT", "X216") and c[11] in ("ALL", "HWC"):
                        values.setdefault(c[0], {})[f"{c[6]}|{c[11]}"] = float(c[14])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out: dict[str, Any] = {"schemaVersion": 1, "createdAt": _now(), "url": NOTGEN, "sha256": digest.hexdigest(),
                           "member": member, "cells": values, "areas": {}}
    for code, cells in values.items():
        total, inf = cells.get("TOT|ALL"), cells.get("TOT|HWC")
        coll_total, coll_inf = cells.get("X216|ALL", 0.0), cells.get("X216|HWC", 0.0)
        if total is None or inf is None:
            continue
        den, num = total - coll_total, inf - coll_inf
        out["areas"][code] = {"numerator": num, "denominator": den, "value": num / den * 100 if den else None,
                              "collectiveRowsPresent": {"ALL": "X216|ALL" in cells, "HWC": "X216|HWC" in cells}}
    italy = values.get("IT", {}).get("TOT|ALL")
    out["gate"] = {"farmsItaly": italy, "expected": FARMS_IT_2010, "pass": italy == FARMS_IT_2010,
                   "towns": sum(1 for t in TOWNS if t in out["areas"])}
    return out


def regione_tavole() -> dict[str, Any]:
    out: dict[str, Any] = {"schemaVersion": 1, "createdAt": _now(), "url": RT_TAVOLE, "note": "Sonda: non è un dato pubblicato."}
    try:
        data = _get(RT_TAVOLE, 300)
        out.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), magic=data[:8].hex())
        sheets: dict[str, Any] = {}
        if data[:2] == b"PK":
            import openpyxl
            book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            for sh in book.worksheets:
                rows = [[c for c in r] for r in sh.iter_rows(values_only=True)]
                sheets[sh.title] = _sheet_summary(rows)
        else:
            import xlrd
            book = xlrd.open_workbook(file_contents=data)
            for sh in book.sheets():
                rows = [sh.row_values(i) for i in range(sh.nrows)]
                sheets[sh.name] = _sheet_summary(rows)
        out["sheets"] = sheets
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"[:400]
    return out


def _sheet_summary(rows: list[list[Any]]) -> dict[str, Any]:
    text = lambda r: " | ".join(str(c) for c in r if c not in (None, ""))  # noqa: E731
    return {"head": [text(r)[:300] for r in rows[:12]],
            "connesse": [text(r)[:300] for r in rows if re.search(r"conness|remunerativ|multifunz", text(r), re.I)][:20],
            "versilia": [text(r)[:300] for r in rows if re.search(r"Camaiore|Massarosa|Viareggio|Stazzema", text(r))][:20],
            "rows": len(rows)}


def build() -> list[Path]:
    paths = []
    for path, func in ((OUT_BENCH, bench2020), (OUT_2010, informatization2010), (OUT_RT, regione_tavole)):
        try:
            payload = func()
        except Exception as exc:  # noqa: BLE001
            payload = {"schemaVersion": 1, "createdAt": _now(), "error": f"{type(exc).__name__}: {exc}"[:500]}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        paths.append(path)
    return paths


if __name__ == "__main__":
    for p in build():
        print(p)
