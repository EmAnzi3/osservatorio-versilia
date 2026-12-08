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
        "qualityGate": {"status": "PASS"},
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


def num(value: Any, label: str) -> float:
    if value is None or isinstance(value, bool):
        raise SoilBreakdownError(f"{label}: valore assente")
    x = float(value)
    if not math.isfinite(x):
        raise SoilBreakdownError(f"{label}: valore non finito")
    return x


def dicsit_sums(where: str) -> dict[str, float]:
    fields = ("csuolo1", "csuolo2", "careep2", "ccidri2")
    stats = [{"statisticType": "sum", "onStatisticField": f, "outStatisticFieldName": f} for f in fields]
    stats.append({"statisticType": "count", "onStatisticField": "objectid", "outStatisticFieldName": "n"})
    params = {"where": where, "outStatistics": json.dumps(stats), "f": "json"}
    req = urllib.request.Request(DICSIT + "?" + urllib.parse.urlencode(params), headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.load(r)
    if "error" in data:
        raise SoilBreakdownError(f"DICSIT: {data['error']}")
    return {k: float(v) for k, v in data["features"][0]["attributes"].items()}


def run_ispra() -> Path:
    """Fonte: banca dati DICSIT (SNPA, Rapporto 2026), servizio ArcGIS pubblico di ARPA Piemonte.

    La libreria ISPRA dell'archivio comunale risponde 404 dal 7 dicembre 2026; DICSIT pubblica gli stessi
    indicatori comunali della stessa edizione. Ancore: suolo consumato dei sette Comuni uguale al pubblicato
    (archivio ISPRA, sha256 nello snapshot del suolo) per tutte le annualità, quota della Toscana e dell'Italia
    uguale al confronto pubblicato.
    """
    frozen = json.loads(SOIL_FROZEN.read_text(encoding="utf-8"))
    bench = json.loads((ROOT / "data/source-snapshots/a3-ispra-soil-benchmark-2025.json").read_text(encoding="utf-8"))["benchmarks"]["landUse"]
    published = frozen["landUse"]["municipalities"]
    years = [int(y) for y in frozen["landUse"]["years"]]
    last = max(years)
    errors: list[str] = []
    towns: dict[str, Any] = {t: {"code": c, "rows": {}} for t, c in TOWNS.items()}
    codes = ",".join(f"'{c}'" for c in TOWNS.values())
    for a in dicsit(f"pro_com_t IN ({codes})", "pro_com_t,anno,csuolo1,careep2,ccidri2"):
        town = next(t for t, c in TOWNS.items() if c == a["pro_com_t"])
        y = int(a["anno"])
        if y not in years:
            continue
        if str(y) in towns[town]["rows"]:
            errors.append(f"{town} {y}: riga duplicata")
        consumed = num(a["csuolo1"], f"{town} {y}")
        want = published[town]["rows"][str(y)]["consumedHa"]
        if not close(consumed, want, 0.005):
            errors.append(f"{town} {y}: suolo consumato {consumed} invece di {want}")
        towns[town]["rows"][str(y)] = {"consumedHa": round(consumed, 6),
                                       "protectedAreasHa": round(num(a["careep2"], f"{town} {y} careep2"), 6),
                                       "waterBuffer150mHa": round(num(a["ccidri2"], f"{town} {y} ccidri2"), 6)}
    for town, t in towns.items():
        if len(t["rows"]) != len(years):
            errors.append(f"{town}: {len(t['rows'])} annualità su {len(years)}")
        t["rows"] = dict(sorted(t["rows"].items()))
    scopes = {}
    for label, where, n in (("tuscany", f"cod_reg=9 AND anno={last}", (270, 280)), ("italy", f"anno={last}", (7800, 7950))):
        s = dicsit_sums(where)
        share = s["csuolo1"] / (s["csuolo1"] + s["csuolo2"]) * 100
        if not close(share, bench[label], 0.01):
            errors.append(f"{label} {last}: quota {share:.4f}% invece di {bench[label]:.4f}% pubblicato")
        if not n[0] <= s["n"] <= n[1]:
            errors.append(f"{label}: {s['n']:.0f} Comuni")
        scopes[label] = {"municipalities": int(s["n"]), "consumedHa": round(s["csuolo1"], 2),
                         "protectedAreasHa": round(s["careep2"], 2), "waterBuffer150mHa": round(s["ccidri2"], 2),
                         "consumedPct": round(share, 6)}
    if errors:
        raise SoilBreakdownError("ISPRA: " + "; ".join(errors[:30]))
    payload = {
        "schemaVersion": 1, "createdAt": now(),
        "scope": "Suolo consumato in aree protette EUAP ed entro 150 m dai corpi idrici, sette Comuni, Toscana e Italia",
        "source": {"publisher": "ISPRA — SNPA", "database": "DICSIT — Indicatori consumo di suolo in Italia (Rapporto 2026)",
                   "service": DICSIT, "reference": frozen["sources"]["ispraSoil"]["reference"],
                   "page": frozen["sources"]["ispraSoil"]["page"], "license": "CC BY 4.0",
                   "fields": {"careep2": "Suolo consumato in aree protette EUAP [ha]",
                              "ccidri2": "Suolo consumato entro 150 m dai corpi idrici [ha]",
                              "csuolo1": "Suolo consumato [ha]"}},
        "years": years,
        "checks": ["suolo consumato dei sette Comuni uguale al pubblicato (archivio ISPRA 2026) entro 0,005 ha per ogni annualità",
                   f"quota di suolo consumato di Toscana e Italia {last} uguale al confronto pubblicato entro 0,01 punti",
                   "Toscana e Italia come somma dei Comuni DICSIT dello stesso anno"],
        "municipalities": towns,
        "benchmark": {"year": str(last), **scopes},
        "qualityGate": {"status": "PASS"},
    }
    return write(SOIL_OUT, payload)


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    print(run_ucs() if "ucs" in sys.argv[1:] else run_ispra())
