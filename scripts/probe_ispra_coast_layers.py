#!/usr/bin/env python3
"""Sonda dei tratti di costa ISPRA (Assetto costiero 2000, 2006, 2020) dei quattro Comuni costieri.

`update_source_data.py ispra-coast-layers` interroga i FeatureServer pubblici del Portale Coste ISPRA
(CC BY 4.0) e scrive in `data/source-probes/lotto10-ispra-assetto-<anno>.json` tutti gli attributi
e le geometrie (coordinate in EPSG:25832, metri) dei tratti con `cod_istat` di Camaiore, Forte dei
Marmi, Pietrasanta e Viareggio, più i totali della Toscana per tipo di costa. Non modifica il
catalogo: serve a verificare se i valori comunali 2020 pubblicati (costa protetta, dinamica
2006–2020) si riproducono dai tratti, prima di calcolare 2000 e 2006 con la stessa regola.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
import urllib.parse
from pathlib import Path
from typing import Any

import release_period_probes as probes

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://sinacloud.isprambiente.it/arcgisadv/rest/services/coste/Assetto_costiero_anno_{year}/FeatureServer/0"
YEARS = (2000, 2006, 2020)
# `cod_istat` = codice regione (9 = Toscana) seguito dal codice comunale a sei cifre; si accetta anche la forma breve.
TOWNS = {9046005: "Camaiore", 9046013: "Forte dei Marmi", 9046024: "Pietrasanta", 9046033: "Viareggio",
         46005: "Camaiore", 46013: "Forte dei Marmi", 46024: "Pietrasanta", 46033: "Viareggio"}
TUSCANY = "(cod_istat >= 9000000 AND cod_istat < 10000000) OR (cod_istat >= 45000 AND cod_istat < 54000)"
OUT_SR = 25832
PAGE = 1000


def _get(url: str, params: dict[str, Any]) -> dict[str, Any]:
    query = urllib.parse.urlencode({**params, "f": "json"})
    for attempt in range(3):
        try:
            data = json.loads(probes.http_fetch(f"{url}?{query}"))
            if "error" in data:
                raise RuntimeError(json.dumps(data["error"], ensure_ascii=False)[:300])
            return data
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))
    raise AssertionError


def _length(paths: list[list[list[float]]]) -> float:
    return sum(math.dist(a, b) for path in paths for a, b in zip(path, path[1:]))


def layer(year: int) -> dict[str, Any]:
    url = BASE.format(year=year)
    meta = _get(url, {})
    where = "cod_istat IN (" + ",".join(str(c) for c in TOWNS) + ")"
    features: list[dict[str, Any]] = []
    offset = 0
    while True:
        page = _get(url + "/query", {"where": where, "outFields": "*", "returnGeometry": "true", "outSR": OUT_SR,
                                     "orderByFields": "objectid_1", "resultOffset": offset, "resultRecordCount": PAGE})
        batch = page.get("features", [])
        for f in batch:
            paths = (f.get("geometry") or {}).get("paths") or []
            features.append({"attributes": f["attributes"], "lengthM": round(_length(paths), 3),
                             "paths": [[[round(x, 2), round(y, 2)] for x, y in p] for p in paths]})
        if not page.get("exceededTransferLimit") and len(batch) < PAGE:
            break
        offset += len(batch)
    count = _get(url + "/query", {"where": where, "returnCountOnly": "true"}).get("count")
    stats = _get(url + "/query", {"where": TUSCANY, "groupByFieldsForStatistics": "tipo_costa",
                                  "outStatistics": json.dumps([{"statisticType": "sum", "onStatisticField": "Shape__Length",
                                                                "outStatisticFieldName": "len"},
                                                               {"statisticType": "count", "onStatisticField": "objectid_1",
                                                                "outStatisticFieldName": "n"}])})
    by_town: dict[str, dict[str, float]] = {}
    for f in features:
        a = f["attributes"]
        slot = by_town.setdefault(TOWNS.get(a.get("cod_istat"), str(a.get("cod_istat"))), {})
        key = f"tipo{a.get('tipo_costa')}|{a.get('descrizion')}|{a.get('tipooperad', '')}|{a.get('modifica_o')}|{a.get('modifica_2006_2020', '')}"
        slot[key] = round(slot.get(key, 0.0) + f["lengthM"], 3)
    blob = json.dumps(features, ensure_ascii=False, separators=(",", ":")).encode()
    return {"year": year, "url": url, "sourceSpatialReference": meta.get("extent", {}).get("spatialReference"),
            "fields": [x.get("name") for x in meta.get("fields", [])], "outSR": OUT_SR, "count": count,
            "features": features, "featuresSha256": hashlib.sha256(blob).hexdigest(),
            "summaryMetres": by_town, "tuscanyStatsShapeLength": stats.get("features")}


def run() -> None:
    out = ROOT / "data" / "source-probes"
    for year in YEARS:
        try:
            result = layer(year)
            status = f"{len(result['features'])} tratti (count {result['count']})"
        except Exception as exc:  # la sonda registra l'errore invece di fermare il workflow
            result, status = {"year": year, "error": str(exc)[:500]}, f"errore: {str(exc)[:200]}"
        doc = {"schemaVersion": 1, "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "note": "Sonda: tratti del Portale Coste ISPRA (CC BY 4.0); non è un dato pubblicato.", "result": result}
        (out / f"lotto10-ispra-assetto-{year}.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n",
                                                                encoding="utf-8")
        print(f"  Assetto costiero {year}: {status}")
