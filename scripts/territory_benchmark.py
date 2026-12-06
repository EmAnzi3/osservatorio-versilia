#!/usr/bin/env python3
"""Confronto Toscana degli indicatori territoriali calcolati su archivi geografici regionali (lotto 11).

Le fonti dei valori comunali coprono tutta la Toscana: reticolo idrografico DCRT 24/2025, grafo Iter.Net 4.48,
archivi delle aree protette, endpoint RTCave. Il bot (`update_source_data.py lotto11-territory`) riscarica gli
stessi archivi, ricalcola i sette Comuni con le funzioni del generatore v1.37 (`generate_territorio_v137_snapshot`)
e scrive lo snapshot solo se i sette Comuni coincidono con quelli pubblicati; poi calcola la Toscana con la stessa
regola sul confine regionale Istat al 1° gennaio 2026 (Reg01012026_g, COD_REG 9, EPSG:3003). L'Italia non ha una
fonte con la stessa regola (archivi regionali): `italy` resta nullo.

In build (`materialize_closure_benchmarks.py`) `apply_benchmark` aggiunge `meta.benchmark` sulla lettura
confrontabile, con la stessa unità della lettura: densità in km/km² per reticolo e grafo, quota del territorio per
le aree protette, siti per 100 km² per RTCave.
"""
from __future__ import annotations

import base64
import datetime as dt
import gzip
import hashlib
import json
import math
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = "data/source-snapshots/territorio-toscana-benchmark-2026.json"
FROZEN = "data/source-snapshots/territorio-v137-official.json"
EXTRACTIVE = "data/source-snapshots/attivita-estrattive-v128.json"
METRICS = ("managedReticulumLength", "roadNetworkProfile", "protectedNaturalAreas", "extractiveSites")
KM_TOL = 0.003      # km, come validate_managed_against_existing del generatore
HA_TOL = 0.01       # ha
RTCAVE_URL = "https://cave.regione.toscana.it/api/v1/cave_public"


class TerritoryError(RuntimeError):
    pass


def _close(a: float, b: float, tol: float) -> bool:
    return math.isclose(float(a), float(b), rel_tol=0, abs_tol=tol)


def tuscany_polygon(zip_path: Path, work: Path):
    """Confine regionale Istat generalizzato (stesso archivio dei confini comunali), in EPSG:3003."""
    import zipfile
    import geopandas as gpd
    import generate_territorio_v137_snapshot as g
    folder = work / "region"
    folder.mkdir()
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(folder)
    shp = next(iter(folder.rglob("Reg01012026_g_WGS84.shp")), None)
    if not shp:
        raise TerritoryError("Istat: shapefile regionale non trovato")
    frame = gpd.read_file(shp, engine="pyogrio")
    frame = frame[frame["COD_REG"].astype(int) == 9].to_crs(3003)
    if len(frame) != 1:
        raise TerritoryError("Istat: Toscana non univoca nel file regionale")
    return g.safe_geom(frame.geometry.iloc[0]), shp.name


def lines_km_in(frame, polygon) -> float:
    """Km di linee dentro il poligono: le linee interamente contenute contano intere, le altre si tagliano."""
    import shapely
    shapely.prepare(polygon)
    geoms = frame.geometry.values
    inside = shapely.contains_properly(polygon, geoms)
    km = float(shapely.length(geoms[inside]).sum())
    rest = geoms[~inside]
    touching = rest[shapely.intersects(polygon, rest)]
    km += float(shapely.length(shapely.intersection(touching, polygon)).sum())
    return km / 1000


def check_towns(label: str, computed: dict[str, dict], frozen: dict[str, dict], fields: dict[str, float]) -> list[str]:
    errors = []
    for town, values in frozen.items():
        for field, tol in fields.items():
            got, want = _get(computed[town], field), _get(values, field)
            if not _close(got, want, tol):
                errors.append(f"{label} {town} {field}: {got} invece di {want}")
    return errors


def _get(obj: dict, dotted: str) -> float:
    for part in dotted.split("."):
        obj = obj[part]
    return float(obj)


def protected_in(frames, mask) -> dict[str, Any]:
    """Stesse unioni per categoria di `build_protected` del generatore, su una sola maschera."""
    import generate_territorio_v137_snapshot as g
    u = {key: g.union_frame(frame) for key, frame in frames.items()}
    natura = g.geom_union(u["zsc"], u["zps"], u["zscZps"])
    parks = g.geom_union(u["parksNational"], u["reservesNational"], u["parksRegional"], u["parksProvincial"], u["reservesRegional"])
    categories = {"parksReserves": parks, "anpil": u["anpil"], "natura2000": natura,
                  "zsc": g.geom_union(u["zsc"], u["zscZps"]), "zps": g.geom_union(u["zps"], u["zscZps"]), "ramsar": u["ramsar"]}
    total = g.geom_union(parks, u["anpil"], natura, u["ramsar"])
    area = lambda geom: 0.0 if geom is None or geom.is_empty else geom.intersection(mask).area / 10_000
    return {"municipalAreaHa": mask.area / 10_000, "totalUnionHa": area(total),
            "categoriesHa": {key: area(geom) for key, geom in categories.items()}}


def rtcave_counts(records: list[dict]) -> dict[str, int]:
    """Stesse regole di `materialize_attivita_estrattive_v128.rtcave_parts` (valori originali del JSON)."""
    import materialize_attivita_estrattive_v128 as m
    return {p["key"]: p["value"] for p in m.rtcave_parts(records)}


def build(work: Path, fetch_bytes=None) -> dict[str, Any]:
    import generate_territorio_v137_snapshot as g
    frozen = json.loads((ROOT / FROZEN).read_text(encoding="utf-8"))
    files = {}
    paths = {"boundaries": work / "istat.zip", "reticulum": work / "reticulum.zip", "roads": work / "roads.zip"}
    for key, url in (("boundaries", g.ISTAT_BOUNDARIES), ("reticulum", g.RETICULUM), ("roads", g.ROADS)):
        files[key] = g.download(url, paths[key])
    expected = {"boundaries": frozen["measurementBoundary"]["acquisition"]["sha256"],
                "reticulum": frozen["sources"]["regioneHydrography"]["acquisition"]["sha256"],
                "roads": frozen["sources"]["regioneIterNet"]["acquisition"]["sha256"]}
    changed = sorted(k for k in expected if files[k]["sha256"] != expected[k])
    errors: list[str] = []

    towns, versilia, areas, _ = g.load_boundaries(paths["boundaries"], work)
    region, region_layer = tuscany_polygon(paths["boundaries"], work)
    region_km2 = region.area / 1_000_000

    # Reticolo: rete completa e rete gestita (RETGESLR79 = SI); per i Comuni la gestita è quella del Consorzio
    # Toscana Nord come nel valore pubblicato, per la Toscana quella di tutti i comprensori.
    full, managed, _ = g.load_reticulum(paths["reticulum"], work)
    reticulum = g.build_reticulum(full, managed, towns, versilia, areas)
    errors += check_towns("Reticolo", reticulum["municipalities"], frozen["reticulum"]["municipalities"],
                          {"fullNetworkKm": KM_TOL, "managedNetworkKm": KM_TOL})
    managed_all = full[full["RETGESLR79"].astype(str) == "SI"]
    ret_full_km = lines_km_in(full, region)
    ret_managed_km = lines_km_in(managed_all, region)

    roads_frame, _ = g.load_roads(paths["roads"], work)
    roads = g.build_roads(roads_frame, towns, versilia, areas)
    errors += check_towns("Grafo", roads["municipalities"], frozen["roadNetworkProfile"]["municipalities"], {"graphKm": KM_TOL})
    road_km = lines_km_in(roads_frame, region)

    protected_frames, protected_provenance = g.load_protected(work)
    protected = g.build_protected(protected_frames, towns, versilia)
    errors += check_towns("Aree protette", protected["municipalities"], frozen["protectedNaturalAreas"]["municipalities"],
                          {"totalUnionHa": HA_TOL, **{f"categoriesHa.{k}": HA_TOL for k in protected["categoryOrder"]}})
    region_protected = protected_in(protected_frames, region)

    raw_bytes = (fetch_bytes or _fetch_bytes)(RTCAVE_URL)
    rtcave_raw = json.loads(raw_bytes)
    if rtcave_raw.get("ok") is not True:
        raise TerritoryError("RTCave: risposta non valida")
    records = rtcave_raw.get("data") or []
    if len({r["codice_rt"] for r in records}) != len(records):
        errors.append("RTCave: codice_rt duplicati")
    published = json.loads((ROOT / EXTRACTIVE).read_text(encoding="utf-8"))["rtcave"]
    codes = {r["cod_istat"] for r in published["records"]}
    keys = ("codice_rt", "cod_istat", "stato", "tipologia", "tipo_produzione")
    now = sorted((tuple(r.get(k) for k in keys) for r in records if str(r.get("cod_istat") or "").zfill(6) in codes), key=str)
    then = sorted((tuple(r.get(k) for k in keys) for r in published["records"]), key=str)
    # L'endpoint è una fotografia continua: se i sette Comuni sono cambiati dalla fotografia pubblicata, il confronto
    # si applica solo dopo aver aggiornato la scheda alla stessa fotografia (update_rtcave_public.py con questo file).
    raw_path = f"data/source-snapshots/rtcave-public-{dt.date.today().isoformat()}.json.gz.b64"
    (ROOT / raw_path).write_bytes(base64.b64encode(gzip.compress(raw_bytes, mtime=0)))

    ucs = build_ucs(work)
    errors += ucs.pop("errors")

    if errors:
        raise TerritoryError("; ".join(errors))
    rt_counts = rtcave_counts(records)
    return {
        "schemaVersion": 1, "metrics": list(METRICS), "year": "2026",
        "region": {"source": "Istat — Confini amministrativi al 1° gennaio 2026, generalizzati", "layer": region_layer,
                   "crs": "EPSG:3003", "areaKm2": region_km2},
        "tuscany": {
            "reticulum": {"fullNetworkKm": ret_full_km, "managedNetworkKm": ret_managed_km,
                          "fullNetworkDensity": ret_full_km / region_km2, "managedNetworkDensity": ret_managed_km / region_km2},
            "roads": {"graphKm": road_km, "graphDensity": road_km / region_km2},
            "protected": {**region_protected, "totalSharePct": region_protected["totalUnionHa"] / (region_km2 * 100) * 100,
                          "categorySharesPct": {k: v / (region_km2 * 100) * 100 for k, v in region_protected["categoriesHa"].items()}},
            "rtcave": {"records": len(records), "counts": rt_counts, "per100Km2": {k: v / region_km2 * 100 for k, v in rt_counts.items()},
                       "rawSnapshot": raw_path, "sha256": hashlib.sha256(raw_bytes).hexdigest(),
                       "versiliaMatchesPublished": now == then,
                       "versiliaDifferences": [list(x) for x in sorted(set(now) ^ set(then), key=str)]},
            "landCover": ucs,
        },
        "sources": {**{k: v for k, v in files.items()}, "protectedLayers": protected_provenance, "rtcave": RTCAVE_URL,
                    "ucs": ucs.get("source"), "changedSinceMunicipalSnapshot": changed},
        "qualityGate": {"status": "PASS", "checks": [
            "sette Comuni ricalcolati uguali allo snapshot pubblicato (reticolo e grafo entro 3 m, aree protette entro 0,01 ha)",
            "UCS: ettari per Comune, anno e classe uguali allo snapshot pubblicato entro 0,01 ha",
            "RTCave: confronto applicabile solo se i record dei sette Comuni coincidono con la scheda pubblicata",
            "Toscana con la stessa regola sul confine regionale Istat (UCS: tutti i poligoni dell'archivio regionale)"]},
        "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


UCS_URL = "http://www502.regione.toscana.it/geoscopio/download/tematici/ucs_rt/USO_E_COPERTURA_DEL_SUOLO_REGIONE_TOSCANA.zip"
UCS_FROZEN = "data/source-snapshots/territorio-ucs-v136.json"
UCS_YEARS = (2007, 2010, 2013, 2016, 2019)


def ucs_masks(frame, yy: str):
    """Classi nell'ordine `valueOrder` dello snapshot UCS (macroclassi, poi dettagli)."""
    c1, c2, c3 = (frame[f"c{i}_{yy}"].astype(str).str.strip() for i in (1, 2, 3))
    return {"artificialized": c1 == "1", "agricultural": c1 == "2", "forest_seminatural_total": c1 == "3",
            "wetlands": c1 == "4", "water": c1 == "5", "forest": c2 == "31", "seminativi": c2 == "21",
            "permanent_crops": c2 == "22", "seminatural_nonforest": c2.isin(["32", "33"]),
            "urban_green_cartographic": c3 == "141"}


def ucs_hectares(frame, area_col: str) -> dict[str, Any]:
    out = {"totalHa": float(frame[area_col].sum()) / 10_000, "rows": {}}
    for year in UCS_YEARS:
        masks = ucs_masks(frame, str(year)[2:])
        out["rows"][str(year)] = {k: float(frame.loc[m, area_col].sum()) / 10_000 for k, m in masks.items()}
    return out


def build_ucs(work: Path) -> dict[str, Any]:
    import subprocess
    import zipfile
    import pyogrio
    import generate_territorio_v137_snapshot as g
    frozen = json.loads((ROOT / UCS_FROZEN).read_text(encoding="utf-8"))
    order = frozen["landCover"]["valueOrder"]
    source = g.download(UCS_URL, work / "ucs.zip")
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
    codes = {name: code for name, code in json.loads((ROOT / FROZEN).read_text(encoding="utf-8"))["measurementBoundary"]["istatCodes"].items()}
    errors, method = [], "area"
    def check(col):
        errs = []
        for town, code in codes.items():
            got = ucs_hectares(frame[frame["codistat"] == code], col)
            want = frozen["landCover"]["municipalities"][town]
            if not _close(got["totalHa"], want["totalHa"], HA_TOL):
                errs.append(f"UCS {town} totale {got['totalHa']} invece di {want['totalHa']}")
            for year, values in want["rows"].items():
                for key, v in zip(order, values):
                    if not _close(got["rows"][year][key], v, HA_TOL):
                        errs.append(f"UCS {town} {year} {key}: {got['rows'][year][key]} invece di {v}")
        return errs
    errors = check("area")
    if errors:
        geo = pyogrio.read_dataframe(shp, columns=["codistat"])
        frame["geomArea"] = geo.geometry.area.values
        method, errors = "geometry", check("geomArea")
    col = "area" if method == "area" else "geomArea"
    tus = ucs_hectares(frame, col)
    shares = {y: {k: v / tus["totalHa"] * 100 for k, v in row.items()} for y, row in tus["rows"].items()}
    return {"errors": errors[:40], "source": {**source, "layer": shp.name, "areaMethod": method, "polygons": len(frame)},
            "valueOrder": order, "totalHa": tus["totalHa"], "hectares": tus["rows"], "sharesPct": shares}


def describe_layer(path: Path, codes: set[str]) -> dict[str, Any]:
    import pyogrio
    info = pyogrio.read_info(path)
    frame = pyogrio.read_dataframe(path)
    attrs = frame.drop(columns="geometry")
    distinct = {c: attrs[c].astype(str).value_counts().head(40).to_dict() for c in attrs.columns if attrs[c].nunique() <= 40}
    hits = attrs[attrs.apply(lambda r: any(str(v).strip().zfill(6) in codes or str(v).strip() in codes for v in r.values), axis=1)]
    return {"features": int(info.get("features", -1)), "crs": str(info.get("crs")), "fields": list(info.get("fields", [])),
            "distinct": distinct, "head": json.loads(attrs.head(5).to_json(orient="records", force_ascii=False)),
            "versiliaRows": json.loads(hits.head(60).to_json(orient="records", force_ascii=False)),
            "totalAreaHa": float(frame.geometry.area.sum()) / 10_000 if frame.crs and frame.crs.is_projected else None}


PRC_LAYERS = {"wmscave": ["rt_piano_cave.giacimenti.rt", "rt_piano_cave.mos.rt", "rt_piano_cave.pmos.rt"],
              "wmsambamm": ["rt_ambamm.idcomuni.rt.poly", "rt_ambamm.idregione.rt.poly"]}
WFS = "https://www502.regione.toscana.it/wmsraster/com.rt.wms.RTmap/wms"


def probe_prc() -> Path:
    """Sonda del piano cave e degli ambiti amministrativi regionali: campi, valori e righe dei sette Comuni."""
    import io
    import urllib.parse
    import zipfile
    codes = set(json.loads((ROOT / FROZEN).read_text(encoding="utf-8"))["measurementBoundary"]["istatCodes"].values())
    out = {"schemaVersion": 1, "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "note": "Sonda: struttura della fonte consultata; non è un dato pubblicato.", "layers": {}}
    with tempfile.TemporaryDirectory(prefix="prc-") as tmp:
        for mapname, layers in PRC_LAYERS.items():
            for layer in layers:
                params = {"map": mapname, "service": "WFS", "version": "2.0.0", "request": "GetFeature",
                          "OUTPUTFORMAT": "application/shapefile", "filename": "lotto11", "typename": layer}
                url = WFS + "?" + urllib.parse.urlencode(params)
                item: dict[str, Any] = {"url": url}
                try:
                    raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "OsservatorioVersilia/1.0"}), timeout=600).read()
                    item.update(sizeBytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
                    folder = Path(tmp) / layer
                    folder.mkdir()
                    with zipfile.ZipFile(io.BytesIO(raw)) as z:
                        z.extractall(folder)
                    item.update(describe_layer(next(folder.rglob("*.shp")), codes))
                except Exception as exc:  # noqa: BLE001
                    item["error"] = f"{type(exc).__name__}: {exc}"[:500]
                out["layers"][f"{mapname}:{layer}"] = item
    path = ROOT / "data" / "source-probes" / "lotto11-prc-struttura.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    return path


def _fetch_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "OsservatorioVersilia/1.0 (+https://osservatorioversilia.it)"})
    return urllib.request.urlopen(req, timeout=120).read()


def run() -> Path:
    with tempfile.TemporaryDirectory(prefix="lotto11-") as tmp:
        snapshot = build(Path(tmp))
    path = ROOT / BENCHMARK
    path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


PRC_BENCHMARK = "data/source-snapshots/prc-toscana-benchmark-2026.json"
PRC_CATEGORIES = {"g": "G", "gp": "GP", "acc": "ACC"}
TUSCAN_PROVINCES = {"045", "046", "047", "048", "049", "050", "051", "052", "053", "100"}
# Decisione di Ema (6/12/2026): la scheda PRC pubblicata riporta gli ettari a tre decimali e la riproiezione dei confini
# regionali (EPSG:6707 → 3003) sposta le linee di pochi decimetri: scarti osservati fino a 0,0019 ha, ammessi fino a 0,005.
PRC_HA_TOL = 0.005


def _wfs_frame(mapname: str, layer: str, work: Path):
    import io
    import urllib.parse
    import zipfile
    import geopandas as gpd
    # Geometrie nel sistema del servizio, riproiettate in EPSG:3003 qui (chiederle già in EPSG:3003 al server allarga
    # gli scarti rispetto alla scheda PRC da 0,002 a 0,01 ha).
    params = {"map": mapname, "service": "WFS", "version": "2.0.0", "request": "GetFeature",
              "OUTPUTFORMAT": "application/shapefile", "filename": "lotto11", "typename": layer}
    url = WFS + "?" + urllib.parse.urlencode(params)
    raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "OsservatorioVersilia/1.0"}), timeout=600).read()
    folder = work / layer
    folder.mkdir()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        z.extractall(folder)
    frame = gpd.read_file(next(folder.rglob("*.shp")), engine="pyogrio")
    if frame.crs is None:
        raise TerritoryError(f"{layer}: CRS assente")
    return frame.to_crs(3003), {"typeName": layer, "map": mapname, "sizeBytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def build_prc(work: Path) -> dict[str, Any]:
    """Piano regionale cave: stessa regola dei Comuni (unione per categoria G/GP/ACC, intersezione con gli ambiti
    amministrativi regionali in EPSG:3003); la Toscana è l'unione dei Comuni toscani dello stesso strato."""
    import generate_territorio_v137_snapshot as g
    published = json.loads((ROOT / EXTRACTIVE).read_text(encoding="utf-8"))["prc"]["towns"]
    deposits, dep_src = _wfs_frame("wmscave", "rt_piano_cave.giacimenti.rt", work)
    comuni, com_src = _wfs_frame("wmsambamm", "rt_ambamm.idcomuni.rt.poly", work)
    comuni["CODCOM"] = comuni["CODCOM"].astype(str).str.zfill(6)
    comuni["CODPROV"] = comuni["CODPROV"].astype(str).str.zfill(3)
    unions = {key: g.union_frame(deposits[deposits["var"].astype(str).str.strip() == code]) for key, code in PRC_CATEGORIES.items()}
    errors = []
    for code, want in published.items():
        part = comuni[comuni["CODCOM"] == code]
        if len(part) != 1:
            errors.append(f"PRC: Comune {code} non univoco negli ambiti amministrativi")
            continue
        mask = g.safe_geom(part.geometry.iloc[0])
        for key in PRC_CATEGORIES:
            ha = 0.0 if unions[key] is None else unions[key].intersection(mask).area / 10_000
            if not _close(ha, want[key][1], PRC_HA_TOL):
                errors.append(f"PRC {want['town']} {key}: {ha:.4f} ha invece di {want[key][1]}")
    if errors:
        raise TerritoryError("; ".join(errors))
    tuscany = comuni[comuni["CODPROV"].isin(TUSCAN_PROVINCES)]
    region = g.safe_geom(__import__("shapely.ops", fromlist=["unary_union"]).unary_union(list(tuscany.geometry)))
    area_ha = region.area / 10_000
    hectares = {key: (0.0 if u is None else u.intersection(region).area / 10_000) for key, u in unions.items()}
    return {"schemaVersion": 1, "metric": "extractivePlanning", "year": "PRC vigente",
            "region": {"source": "Regione Toscana — Ambiti amministrativi, Comuni areali", "municipalities": len(tuscany),
                       "excluded": sorted(set(comuni["CODCOM"]) - set(tuscany["CODCOM"])), "areaHa": area_ha, "crs": "EPSG:3003"},
            "tuscany": {"hectares": hectares, "sharePct": {k: v / area_ha * 100 for k, v in hectares.items()},
                        "counts": {k: int((deposits["var"].astype(str).str.strip() == c).sum()) for k, c in PRC_CATEGORIES.items()}},
            "sources": {"deposits": dep_src, "municipalities": com_src},
            "qualityGate": {"status": "PASS", "checks": ["ettari G, GP e ACC dei sette Comuni uguali allo snapshot pubblicato entro 0,005 ha (riproiezione dei confini, decisione di Ema)",
                                                         "Toscana: unione dei Comuni toscani dello stesso strato degli ambiti amministrativi"]},
            "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def run_prc() -> Path:
    with tempfile.TemporaryDirectory(prefix="lotto11-prc-") as tmp:
        snapshot = build_prc(Path(tmp))
    path = ROOT / PRC_BENCHMARK
    path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------------------------------------------------------
# Applicazione in build (`materialize_closure_benchmarks.py`). `meta.benchmark.byPart` porta, per ogni lettura del
# profilo confrontabile, il valore Toscana, quello Versilia con la stessa unità e, se esiste, la lettura comunale
# con la stessa unità (`townPart`). `tuscany` è il valore della lettura predefinita (`defaultPart`).
METRICS = ("managedReticulumLength", "roadNetworkProfile", "protectedNaturalAreas", "extractiveSites", "landCoverProfile",
           "extractivePlanning")
SOURCES = {
    "managedReticulumLength": ("Regione Toscana — Reticolo idrografico e di gestione, DCRT 24/2025", "https://www.regione.toscana.it/-/reticolo-idrografico-e-di-gestione"),
    "roadNetworkProfile": ("Regione Toscana — Grafo stradale Iter.Net 4.48", "https://www502.regione.toscana.it/geoscopio/download/grafo_stradale/"),
    "protectedNaturalAreas": ("Regione Toscana — Archivi geografici delle aree protette, Natura 2000 e Ramsar", "https://www.regione.toscana.it/sistema-aree-naturali-protette"),
    "extractiveSites": ("Regione Toscana — RTCave, endpoint pubblico", "https://cave.regione.toscana.it/"),
    "landCoverProfile": ("Regione Toscana — Uso e copertura del suolo (UCS) 2007–2019", "https://dati.toscana.it/dataset/ucs"),
    "extractivePlanning": ("Regione Toscana — Piano regionale cave, giacimenti e ambiti amministrativi", "https://www.regione.toscana.it/piano-regionale-cave"),
}


def _it(x: float, digits: int = 1) -> str:
    return f"{x:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _parts(obj: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {p["key"]: p for p in obj.get("parts") or []}


def _entries(key: str, metric: dict[str, Any], snap: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], str, str]:
    t = snap["tuscany"]
    frozen = json.loads((ROOT / FROZEN).read_text(encoding="utf-8"))
    v_area = frozen["reticulum"]["versilia"]["unionAreaKm2"]
    agg = _parts(metric["aggregate"])
    area = snap["region"]["areaKm2"]
    if key == "managedReticulumLength":
        r = t["reticulum"]
        full = {"label": "Densità del reticolo complessivo", "unit": "km_per_km2", "tuscany": r["fullNetworkDensity"],
                "versilia": agg["density"]["value"], "townPart": "density",
                "versiliaNote": "Km del reticolo complessivo / km² del perimetro unito dei sette Comuni."}
        managed = {"label": "Densità del reticolo in gestione", "unit": "km_per_km2", "tuscany": r["managedNetworkDensity"],
                   "versilia": frozen["reticulum"]["versilia"]["managedNetworkKm"] / v_area,
                   "versiliaNote": "Km in gestione al Consorzio 1 Toscana Nord / km² del perimetro unito dei sette Comuni."}
        note = (f"Km del reticolo per km² di territorio. Toscana: {_it(r['fullNetworkKm'], 0)} km di reticolo complessivo e "
                f"{_it(r['managedNetworkKm'], 0)} km in gestione (tutti i comprensori) su {_it(area, 0)} km²; per la Versilia il "
                "reticolo in gestione è quello del Consorzio 1 Toscana Nord, come nel valore pubblicato.")
        return {"full": full, "density": full, "managed": managed}, "density", note
    if key == "roadNetworkProfile":
        e = {"label": "Densità del grafo", "unit": "km_per_km2", "tuscany": t["roads"]["graphDensity"],
             "versilia": agg["density"]["value"], "townPart": "density",
             "versiliaNote": "Km del grafo Iter.Net / km² del perimetro unito dei sette Comuni."}
        note = f"Km del grafo Iter.Net per km² di territorio. Toscana: {_it(t['roads']['graphKm'], 0)} km su {_it(area, 0)} km²."
        return {"length": e, "density": e}, "density", note
    if key == "protectedNaturalAreas":
        p = t["protected"]
        shares = {"total": p["totalSharePct"], **p["categorySharesPct"]}
        out = {k: {"label": agg[k]["label"], "unit": "percent", "tuscany": shares[k], "versilia": agg[k]["value"], "townPart": k}
               for k in shares if k in agg}
        note = (f"Quota del territorio con la stessa unione geometrica delle categorie usata per i Comuni. Toscana: "
                f"{_it(p['totalUnionHa'] / 100, 0)} km² tutelati su {_it(area, 0)} km².")
        return out, "total", note
    if key == "extractiveSites":
        r = t["rtcave"]
        out = {k: {"label": f"{agg[k]['label']} ogni 100 km²", "unit": "per100Km2", "tuscany": v, "versilia": agg[k]["value"] / v_area * 100,
                    "versiliaNote": f"{agg[k]['value']} record / {_it(v_area, 1)} km² dei sette Comuni × 100."}
               for k, v in r["per100Km2"].items() if k in agg}
        note = (f"Siti RTCave ogni 100 km² di territorio, stessa fotografia dell'endpoint per Comuni e Toscana "
                f"({r['records']} record in Toscana su {_it(area, 0)} km²; Versilia {_it(v_area, 1)} km²).")
        return out, "total", note
    if key == "landCoverProfile":
        lc = t["landCover"]
        series = metric["aggregate"].get("coverSeries") or {}
        out = {}
        for k in lc["valueOrder"]:
            vs = series.get(k) or {}
            years = [str(y) for y in vs.get("years") or []]
            out[k] = {"label": next((d.get("shortLabel") or d["label"] for d in metric.get("categoryDefinitions") or [] if d["key"] == k), k),
                      "unit": "percent", "tuscany": lc["sharesPct"]["2019"][k], "versilia": dict(zip(years, vs.get("pct") or [])).get("2019"),
                      "tuscanyByYear": {y: row[k] for y, row in lc["sharesPct"].items()},
                      "versiliaByYear": dict(zip(years, vs.get("pct") or []))}
        note = (f"Quota sul totale UCS, stessa regola dei Comuni (Σ ettari della classe / Σ ettari UCS) su tutti i "
                f"{_it(lc['source']['polygons'], 0)} poligoni dell'archivio regionale.")
        return out, "artificialized", note
    raise TerritoryError(key)


def _prc_entries(metric: dict[str, Any], prc: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], str, str]:
    agg = _parts(metric["aggregate"])
    out = {}
    for k in PRC_CATEGORIES:
        # stessa unità della lettura pubblicata ('%', due decimali): le quote PRC sono frazioni di punto
        e = {"label": agg[f"{k}_pct"]["label"], "unit": "%", "tuscany": prc["tuscany"]["sharePct"][k],
             "versilia": agg[f"{k}_pct"]["value"], "townPart": f"{k}_pct"}
        out[f"{k}_pct"] = e
        out[f"{k}_ha"] = e
    note = (f"Quota del territorio coperta dalle geometrie PRC, stessa regola dei Comuni (unione per categoria, ambiti "
            f"amministrativi regionali). Toscana: giacimenti {_it(prc['tuscany']['hectares']['g'], 0)} ha, giacimenti potenziali "
            f"{_it(prc['tuscany']['hectares']['gp'], 0)} ha, aree contigue {_it(prc['tuscany']['hectares']['acc'], 0)} ha su "
            f"{_it(prc['region']['areaHa'] / 100, 0)} km²; i sette Comuni ricalcolati coincidono con la scheda entro 0,005 ha.")
    return out, "g_pct", note


def apply_benchmark(key: str, metric: dict[str, Any], snap: dict[str, Any], path: str) -> None:
    if key == "extractiveSites" and not snap["tuscany"]["rtcave"]["versiliaMatchesPublished"]:
        published = json.loads((ROOT / EXTRACTIVE).read_text(encoding="utf-8"))["rtcave"]["sha256"]
        if published != snap["tuscany"]["rtcave"]["sha256"]:
            return  # fotografie diverse: nessun confronto finché la scheda non è aggiornata alla stessa fotografia
    if key == "extractivePlanning":
        prc_path = ROOT / PRC_BENCHMARK
        if not prc_path.exists():
            return
        prc = json.loads(prc_path.read_text(encoding="utf-8"))
        if prc.get("qualityGate", {}).get("status") != "PASS":
            raise TerritoryError("PRC: snapshot senza controllo di qualità")
        entries, default, note = _prc_entries(metric, prc)
        path = PRC_BENCHMARK
        year = "PRC vigente"
    else:
        entries, default, note = _entries(key, metric, snap)
        year = {"landCoverProfile": "2019", "extractiveSites": metric["meta"]["year"]}.get(key, str(metric["meta"]["year"]))
    if key == "extractiveSites" and metric["meta"]["year"] != "6 dicembre 2026":
        raise TerritoryError(f"RTCave: scheda alla fotografia {metric['meta']['year']}, confronto al 6 dicembre 2026")
    source, url = SOURCES[key]
    metric["meta"]["benchmark"] = {
        "year": year, "tuscany": entries[default]["tuscany"], "italy": None, "unit": entries[default]["unit"],
        "source": source, "url": url, "sourceSnapshot": path, "defaultPart": default, "byPart": entries,
        "note": note + " Per l'Italia non esiste una fonte con la stessa regola (archivi regionali).",
    }
