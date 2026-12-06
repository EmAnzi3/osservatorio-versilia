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

import datetime as dt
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


def build(work: Path, fetch_json=None) -> dict[str, Any]:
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

    rtcave_raw = (fetch_json or _fetch_json)(RTCAVE_URL)
    if rtcave_raw.get("ok") is not True:
        raise TerritoryError("RTCave: risposta non valida")
    records = rtcave_raw.get("data") or []
    published = json.loads((ROOT / EXTRACTIVE).read_text(encoding="utf-8"))["rtcave"]
    codes = {r["cod_istat"] for r in published["records"]}
    versilia_now = sorted((r for r in records if str(r.get("cod_istat") or "").zfill(6) in codes), key=lambda r: r["codice_rt"])
    versilia_then = sorted(published["records"], key=lambda r: r["codice_rt"])
    keys = ("codice_rt", "cod_istat", "stato", "tipologia", "tipo_produzione")
    if [tuple(r.get(k) for k in keys) for r in versilia_now] != [tuple(r.get(k) for k in keys) for r in versilia_then]:
        errors.append("RTCave: i record dei sette Comuni non coincidono con lo snapshot pubblicato")
    if len({r["codice_rt"] for r in records}) != len(records):
        errors.append("RTCave: codice_rt duplicati")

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
            "rtcave": {"records": len(records), "counts": rt_counts,
                       "per100Km2": {k: v / region_km2 * 100 for k, v in rt_counts.items()}},
        },
        "sources": {**{k: v for k, v in files.items()}, "protectedLayers": protected_provenance, "rtcave": RTCAVE_URL,
                    "changedSinceMunicipalSnapshot": changed},
        "qualityGate": {"status": "PASS", "checks": [
            "sette Comuni ricalcolati uguali allo snapshot pubblicato (reticolo e grafo entro 3 m, aree protette entro 0,01 ha)",
            "record RTCave dei sette Comuni uguali allo snapshot pubblicato (codice, Comune, stato, tipologia, classe produttiva)",
            "Toscana con la stessa regola sul confine regionale Istat"]},
        "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def _fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "OsservatorioVersilia/1.0 (+https://osservatorioversilia.it)"})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def run() -> Path:
    with tempfile.TemporaryDirectory(prefix="lotto11-") as tmp:
        snapshot = build(Path(tmp))
    path = ROOT / BENCHMARK
    path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path
