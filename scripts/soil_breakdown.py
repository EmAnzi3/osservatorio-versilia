#!/usr/bin/env python3
"""Suolo: classi delle superfici artificiali UCS e suolo consumato in aree sensibili ISPRA.

Aggiornatori del bot (`update_source_data.py`):

- `ucs-artificial` (flag `ucsArtificial`): riscarica l'archivio UCS 2007–2019 della Regione Toscana, controlla che
  sia lo stesso file già usato (sha256 dello snapshot v1.36) e che il territorio artificializzato di ogni Comune e
  anno coincida con quello pubblicato (0,01 ha), poi somma gli ettari delle classi di terzo livello del gruppo 1
  per i sette Comuni e per la Toscana (tutti i poligoni dell'archivio). Scrive
  `data/source-snapshots/ucs-artificiali-2007-2019.json`.
- `ispra-soil-sensitive` (flag `ispraSoilSensitive`): riscarica l'archivio comunale ISPRA dell'edizione 2026 già
  usato per il suolo consumato (stesso sha256), legge suolo consumato in aree protette EUAP (`careep2`) e entro
  150 m dai corpi idrici (`ccidri2`) per i sette Comuni, la Toscana e l'Italia, controlla che il suolo consumato
  coincida con quello pubblicato e confronta tutto con la banca dati DICSIT (SNPA, servizio ArcGIS di ARPA
  Piemonte, Rapporto 2026). Scrive `data/source-snapshots/ispra-suolo-aree-sensibili-2025.json`.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import subprocess
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
UCS_FROZEN = ROOT / "data/source-snapshots/territorio-ucs-v136.json"
SOIL_FROZEN = ROOT / "data/source-snapshots/territorio-v137-official.json"
UCS_OUT = ROOT / "data/source-snapshots/ucs-artificiali-2007-2019.json"
SOIL_OUT = ROOT / "data/source-snapshots/ispra-suolo-aree-sensibili-2025.json"
UCS_URL = "http://www502.regione.toscana.it/geoscopio/download/tematici/ucs_rt/USO_E_COPERTURA_DEL_SUOLO_REGIONE_TOSCANA.zip"
DICSIT = "https://webgis.arpa.piemonte.it/server/rest/services/suolo/DICSIT_ITA/MapServer/0/query"
UCS_YEARS = (2007, 2010, 2013, 2016, 2019)
TOWNS = {"Camaiore": "046005", "Forte dei Marmi": "046013", "Massarosa": "046018", "Pietrasanta": "046024",
         "Seravezza": "046028", "Stazzema": "046030", "Viareggio": "046033"}
HA_TOL = 0.01
UA = {"User-Agent": "Mozilla/5.0 (compatible; OsservatorioVersilia-data-audit/1.0)"}

# Classi UCS (Corine Land Cover, terzo livello) del gruppo 1 «Territori modellati artificialmente».
UCS_CLASSES = [
    {"key": "residential", "label": "Tessuto residenziale", "ucs": "111+112", "level": 2, "codes": None, "c2": "11"},
    {"key": "industrial_commercial", "label": "Aree industriali, commerciali e dei servizi", "ucs": "121", "level": 3, "codes": ["121"]},
    {"key": "road_rail", "label": "Reti stradali, ferroviarie e infrastrutture", "ucs": "122", "level": 3, "codes": ["122"]},
    {"key": "ports", "label": "Aree portuali", "ucs": "123", "level": 3, "codes": ["123"]},
    {"key": "airports", "label": "Aeroporti", "ucs": "124", "level": 3, "codes": ["124"]},
    {"key": "extraction", "label": "Aree estrattive", "ucs": "131", "level": 3, "codes": ["131"]},
    {"key": "dumps", "label": "Discariche e depositi", "ucs": "132", "level": 3, "codes": ["132"]},
    {"key": "construction", "label": "Cantieri", "ucs": "133", "level": 3, "codes": ["133"]},
    {"key": "urban_green", "label": "Verde urbano", "ucs": "141", "level": 3, "codes": ["141"]},
    {"key": "sport_leisure", "label": "Aree ricreative e sportive", "ucs": "142", "level": 3, "codes": ["142"]},
]


class SoilBreakdownError(RuntimeError):
    pass


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def close(a: float, b: float, tol: float) -> bool:
    return math.isfinite(a) and math.isfinite(b) and abs(a - b) <= tol


def write(path: Path, payload: dict) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


# --------------------------------------------------------------------------- UCS

def ucs_class_hectares(frame, area_col: str) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for year in UCS_YEARS:
        yy = str(year)[2:]
        c1, c2, c3 = (frame[f"c{i}_{yy}"].astype(str).str.strip() for i in (1, 2, 3))
        art = c1 == "1"
        row = {"artificialized": float(frame.loc[art, area_col].sum()) / 10_000}
        known = None
        for cls in UCS_CLASSES:
            mask = (c2 == cls["c2"]) if cls.get("c2") else c3.isin(cls["codes"])
            mask = mask & art
            known = mask if known is None else (known | mask)
            row[cls["key"]] = float(frame.loc[mask, area_col].sum()) / 10_000
        row["unclassified"] = float(frame.loc[art & ~known, area_col].sum()) / 10_000
        out[str(year)] = row
    return out


def run_ucs() -> Path:
    import pyogrio
    import generate_territorio_v137_snapshot as g

    frozen = json.loads(UCS_FROZEN.read_text(encoding="utf-8"))
    pinned = frozen["sources"]["regioneToscanaUcs"]["sha256"]
    order = frozen["landCover"]["valueOrder"]
    art_i, green_i = order.index("artificialized"), order.index("urban_green_cartographic")
    with tempfile.TemporaryDirectory(prefix="ucs-art-") as tmp:
        work = Path(tmp)
        source = g.download(UCS_URL, work / "ucs.zip")
        if source["sha256"] != pinned:
            raise SoilBreakdownError(f"archivio UCS cambiato: sha256 {source['sha256']} invece di {pinned}")
        folder = work / "ucs"
        with zipfile.ZipFile(work / "ucs.zip") as z:
            z.extractall(folder)
        for seven in list(folder.rglob("*.7z")):
            subprocess.run(["7z", "x", "-y", f"-o{seven.parent}", str(seven)], check=True, stdout=subprocess.DEVNULL)
            seven.unlink()
        shp = next(folder.rglob("UCS_07_19.shp"))
        columns = ["codistat", "area"] + [f"c{i}_{str(y)[2:]}" for y in UCS_YEARS for i in (1, 2, 3)]
        frame = pyogrio.read_dataframe(shp, columns=columns, read_geometry=False)
    frame["codistat"] = frame["codistat"].astype(str).str.zfill(6)
    errors: list[str] = []
    towns: dict[str, Any] = {}
    for town, code in TOWNS.items():
        rows = ucs_class_hectares(frame[frame["codistat"] == code], "area")
        want = frozen["landCover"]["municipalities"][town]["rows"]
        for year, values in want.items():
            got = rows[year]
            if not close(got["artificialized"], values[art_i], HA_TOL):
                errors.append(f"{town} {year}: artificializzato {got['artificialized']:.6f} invece di {values[art_i]}")
            if not close(got["urban_green"], values[green_i], HA_TOL):
                errors.append(f"{town} {year}: verde urbano {got['urban_green']:.6f} invece di {values[green_i]}")
            parts = sum(got[c["key"]] for c in UCS_CLASSES)
            if not close(parts, got["artificialized"], HA_TOL) or got["unclassified"] > HA_TOL:
                errors.append(f"{town} {year}: classi {parts:.6f} su {got['artificialized']:.6f}, non classificato {got['unclassified']:.6f}")
        towns[town] = {"code": code, "rows": {y: {k: round(v, 6) for k, v in r.items()} for y, r in rows.items()}}
    tus = ucs_class_hectares(frame, "area")
    for year, got in tus.items():
        if got["unclassified"] > HA_TOL:
            errors.append(f"Toscana {year}: artificializzato non classificato {got['unclassified']:.6f} ha")
    if errors:
        raise SoilBreakdownError("UCS: " + "; ".join(errors[:30]))
    payload = {
        "schemaVersion": 1, "createdAt": now(),
        "scope": "Classi delle superfici artificiali UCS (gruppo 1) per i sette Comuni e la Toscana, 2007–2019",
        "source": {"publisher": "Regione Toscana", "dataset": "Uso e copertura del suolo (UCS) 2007–2019",
                   "page": "https://dati.toscana.it/dataset/ucs", **source, "layer": "UCS_07_19.shp",
                   "areaField": "area", "classFields": "c1_AA, c2_AA, c3_AA",
                   "license": frozen["sources"]["regioneToscanaUcs"].get("license")},
        "classes": [{k: v for k, v in c.items() if k not in ("codes", "c2")} for c in UCS_CLASSES],
        "years": list(UCS_YEARS),
        "checks": ["archivio identico a quello dello snapshot v1.36 (sha256)",
                   "artificializzato e verde urbano di ogni Comune e anno uguali allo snapshot pubblicato entro 0,01 ha",
                   "somma delle classi uguale all'artificializzato entro 0,01 ha, nessuna superficie artificiale fuori classe"],
        "municipalities": towns,
        "tuscany": {"scope": "tutti i poligoni dell'archivio regionale",
                    "rows": {y: {k: round(v, 6) for k, v in r.items()} for y, r in tus.items()}},
    }
    return write(UCS_OUT, payload)


# --------------------------------------------------------------------------- ISPRA

def dicsit(where: str, fields: str) -> list[dict]:
    params = {"where": where, "outFields": fields, "returnGeometry": "false", "f": "json"}
    req = urllib.request.Request(DICSIT + "?" + urllib.parse.urlencode(params), headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.load(r)
    if "error" in data:
        raise SoilBreakdownError(f"DICSIT: {data['error']}")
    return [f["attributes"] for f in data["features"]]


def dicsit_sum(where: str) -> dict[str, float]:
    stats = [{"statisticType": "sum", "onStatisticField": f, "outStatisticFieldName": f} for f in ("csuolo1", "careep2", "ccidri2")]
    params = {"where": where, "outStatistics": json.dumps(stats), "f": "json"}
    req = urllib.request.Request(DICSIT + "?" + urllib.parse.urlencode(params), headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.load(r)
    if "error" in data:
        raise SoilBreakdownError(f"DICSIT: {data['error']}")
    return {k: float(v) for k, v in data["features"][0]["attributes"].items()}


def sheet_rows(wb, name: str, key: str) -> tuple[list[str], dict[int, dict[str, Any]]]:
    if name not in wb.sheetnames:
        raise SoilBreakdownError(f"foglio {name} assente; fogli: {wb.sheetnames[:40]}")
    rows = wb[name].iter_rows(values_only=True)
    headers = [str(h) if h is not None else "" for h in next(rows)]
    out = {}
    for raw in rows:
        try:
            out[int(raw[headers.index(key)])] = dict(zip(headers, raw))
        except (TypeError, ValueError, IndexError):
            continue
    return headers, out


def num(value: Any, label: str) -> float:
    if value is None or isinstance(value, bool):
        raise SoilBreakdownError(f"{label}: valore assente")
    x = float(value)
    if not math.isfinite(x):
        raise SoilBreakdownError(f"{label}: valore non finito")
    return x


def run_ispra() -> Path:
    import openpyxl
    import generate_territorio_v137_snapshot as g

    frozen = json.loads(SOIL_FROZEN.read_text(encoding="utf-8"))
    acq = frozen["sources"]["ispraSoil"]["acquisition"]
    published = frozen["landUse"]["municipalities"]
    years = [int(y) for y in frozen["landUse"]["years"]]
    last = max(years)
    with tempfile.TemporaryDirectory(prefix="ispra-sens-") as tmp:
        path = Path(tmp) / "ispra.xlsx"
        source = g.download(acq["url"], path)
        if source["sha256"] != acq["sha256"]:
            raise SoilBreakdownError(f"archivio ISPRA cambiato: sha256 {source['sha256']} invece di {acq['sha256']}")
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        errors: list[str] = []
        towns: dict[str, Any] = {}
        sheets = {y: sheet_rows(wb, f"Comuni_{y}", "pro_com") for y in years}
        missing = {y: [f for f in ("careep2", "ccidri2", "csuolo1") if f not in h] for y, (h, _) in sheets.items()}
        if any(missing.values()):
            raise SoilBreakdownError(f"campi assenti: {missing}; intestazioni {last}: {sheets[last][0]}")
        for town, code in TOWNS.items():
            rows = {}
            for y in years:
                r = sheets[y][1].get(int(code))
                if r is None:
                    raise SoilBreakdownError(f"{town}: assente in Comuni_{y}")
                consumed = num(r["csuolo1"], f"{town} {y}")
                want = published[town]["rows"][str(y)]["consumedHa"]
                if not close(consumed, want, 0.005):
                    errors.append(f"{town} {y}: suolo consumato {consumed} invece di {want}")
                rows[str(y)] = {"consumedHa": round(consumed, 6),
                                "protectedAreasHa": round(num(r["careep2"], f"{town} {y} careep2"), 6),
                                "waterBuffer150mHa": round(num(r["ccidri2"], f"{town} {y} ccidri2"), 6)}
            towns[town] = {"code": code, "rows": rows}
        _, regions = sheet_rows(wb, f"Regioni_{last}", "cod_reg")
        _, national = sheet_rows(wb, f"Nazionale_{last}", "cod_naz")
        if 9 not in regions or 0 not in national:
            raise SoilBreakdownError("righe Toscana/Italia assenti")
        bench = {}
        for label, r in (("tuscany", regions[9]), ("italy", national[0])):
            bench[label] = {"consumedHa": num(r["csuolo1"], label), "protectedAreasHa": num(r.get("careep2"), f"{label} careep2"),
                            "waterBuffer150mHa": num(r.get("ccidri2"), f"{label} ccidri2")}
        wb.close()
    # Ancora indipendente: banca dati DICSIT (SNPA), stessa edizione.
    anchor: dict[str, Any] = {"service": DICSIT, "rows": {}}
    codes = ",".join(f"'{c}'" for c in TOWNS.values())
    for a in dicsit(f"pro_com_t IN ({codes})", "pro_com_t,anno,csuolo1,careep2,ccidri2"):
        town = next(t for t, c in TOWNS.items() if c == a["pro_com_t"])
        y = str(int(a["anno"]))
        if y not in towns[town]["rows"]:
            continue
        mine = towns[town]["rows"][y]
        for field, key in (("csuolo1", "consumedHa"), ("careep2", "protectedAreasHa"), ("ccidri2", "waterBuffer150mHa")):
            if not close(float(a[field]), mine[key], 0.005):
                errors.append(f"DICSIT {town} {y} {field}: {a[field]} invece di {mine[key]}")
        anchor["rows"].setdefault(town, []).append(y)
    for label, where in (("tuscany", f"cod_reg=9 AND anno={last}"), ("italy", f"anno={last}")):
        s = dicsit_sum(where)
        anchor[label] = s
        for field, key in (("csuolo1", "consumedHa"), ("careep2", "protectedAreasHa"), ("ccidri2", "waterBuffer150mHa")):
            if not close(s[field], bench[label][key], max(2.0, bench[label][key] * 2e-4)):
                errors.append(f"DICSIT {label} {last} {field}: somma comuni {s[field]} invece di {bench[label][key]}")
    if any(len(v) != len(years) for v in anchor["rows"].values()) or len(anchor["rows"]) != len(TOWNS):
        errors.append("DICSIT: copertura dei sette Comuni incompleta")
    if errors:
        raise SoilBreakdownError("ISPRA: " + "; ".join(errors[:30]))
    payload = {
        "schemaVersion": 1, "createdAt": now(),
        "scope": "Suolo consumato in aree protette EUAP ed entro 150 m dai corpi idrici, sette Comuni, Toscana e Italia",
        "source": {"publisher": "ISPRA — SNPA", "reference": frozen["sources"]["ispraSoil"]["reference"],
                   "page": frozen["sources"]["ispraSoil"]["page"], **source, "license": "CC BY 4.0",
                   "fields": {"careep2": "Suolo consumato in aree protette EUAP [ha]",
                              "ccidri2": "Suolo consumato entro 150 m dai corpi idrici [ha]",
                              "csuolo1": "Suolo consumato [ha]"}},
        "years": years,
        "checks": ["archivio identico a quello del suolo consumato pubblicato (sha256)",
                   "suolo consumato dei sette Comuni uguale al pubblicato entro 0,005 ha",
                   "valori dei sette Comuni uguali alla banca dati DICSIT (SNPA) entro 0,005 ha",
                   f"Toscana e Italia {last} uguali alla somma dei Comuni DICSIT"],
        "municipalities": towns,
        "benchmark": {"year": str(last), **bench},
        "anchor": anchor,
    }
    return write(SOIL_OUT, payload)


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    print(run_ucs() if "ucs" in sys.argv[1:] else run_ispra())
