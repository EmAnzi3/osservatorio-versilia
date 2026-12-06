#!/usr/bin/env python3
"""Sonda dell'archivio UCS della Regione Toscana (lotto 11), eseguita sui runner GitHub.

`update_source_data.py lotto11-ucs-probe` scarica `USO_E_COPERTURA_DEL_SUOLO_REGIONE_TOSCANA.zip` (archivio 7z con
un database Spatialite), ne estrae il contenuto e scrive in `data/source-probes/lotto11-ucs-struttura.json` impronta,
strati, campi, numero di poligoni, sistema di riferimento e le prime righe degli attributi, con i valori distinti dei
campi a bassa cardinalità. Non modifica il catalogo: serve a scrivere il confronto Toscana sul formato reale.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = "http://www502.regione.toscana.it/geoscopio/download/tematici/ucs_rt/USO_E_COPERTURA_DEL_SUOLO_REGIONE_TOSCANA.zip"
OUT = ROOT / "data" / "source-probes" / "lotto11-ucs-struttura.json"
UA = {"User-Agent": "Mozilla/5.0 (compatible; OsservatorioVersilia-data-audit/1.0)"}


def download(url: str, dest: Path) -> dict:
    h, size = hashlib.sha256(), 0
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=1800) as r, dest.open("wb") as out:
        while chunk := r.read(1 << 20):
            out.write(chunk)
            h.update(chunk)
            size += len(chunk)
    return {"url": url, "sizeBytes": size, "sha256": h.hexdigest()}


def extract(path: Path, folder: Path) -> list[str]:
    with zipfile.ZipFile(path) as z:
        z.extractall(folder)
    for seven in list(folder.rglob("*.7z")):
        subprocess.run(["7z", "x", "-y", f"-o{seven.parent}", str(seven)], check=True, stdout=subprocess.DEVNULL)
        seven.unlink()
    return sorted(str(p.relative_to(folder)) + f" ({p.stat().st_size} B)" for p in folder.rglob("*") if p.is_file())


def describe(db: Path) -> dict:
    import pyogrio
    layers = {}
    for name, geom in pyogrio.list_layers(db):
        info = pyogrio.read_info(db, layer=name)
        frame = pyogrio.read_dataframe(db, layer=name, read_geometry=False, max_features=20000)
        distinct = {c: frame[c].astype(str).value_counts().head(60).to_dict() for c in frame.columns if frame[c].nunique() <= 60}
        layers[name] = {"geometryType": geom, "crs": str(info.get("crs")), "features": int(info.get("features", -1)),
                        "fields": list(info.get("fields", [])), "dtypes": [str(d) for d in info.get("dtypes", [])],
                        "head": json.loads(frame.head(8).to_json(orient="records", force_ascii=False)),
                        "distinctFirst20000": distinct}
    return layers


def run() -> Path:
    with tempfile.TemporaryDirectory(prefix="ucs-") as tmp:
        work = Path(tmp)
        source = download(URL, work / "ucs.zip")
        folder = work / "x"
        files = extract(work / "ucs.zip", folder)
        dbs = [p for p in folder.rglob("*") if p.suffix.lower() in (".sqlite", ".db", ".gpkg", ".shp")]
        probe = {"schemaVersion": 1, "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "note": "Sonda: struttura della fonte consultata; non è un dato pubblicato.", "source": source,
                 "files": files, "databases": {str(p.relative_to(folder)): describe(p) for p in dbs}}
    OUT.write_text(json.dumps(probe, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    print(f"Sonda UCS scritta in {OUT.relative_to(ROOT)}")
    return OUT
