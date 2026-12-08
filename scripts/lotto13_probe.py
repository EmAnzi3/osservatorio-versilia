#!/usr/bin/env python3
"""Sonda unica del lotto 13 (agricoltura), eseguita sui runner GitHub; non modifica il catalogo.

1. Censimento 2020, confronto Toscana/Italia: righe SDMX grezze per ITE1 e IT degli stessi dataflow usati per i Comuni
   (età del capo azienda, attività connesse, informatizzazione, innovazione, conduttore per sesso, colture ARU).
2. Censimento 2010, storico: archivi Istat `censtatv5db/Agricoltura` (elenco della cartella se disponibile, più una
   lista di nomi candidati). Per ogni archivio trovato: membri, intestazione, valori distinti per colonna e righe dei
   sette Comuni, di ITE1 e di IT (codici ed etichette), così da fissare le regole di lettura senza un secondo giro.

Esito in `data/source-probes/lotto13-agriculture.json`.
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
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "Mozilla/5.0 (compatible; OsservatorioVersilia-data-audit/1.0)"}
SDMX = "https://esploradati.istat.it/SDMXWS/rest/data/"
FLOWS = {  # etichetta: (dataflow, chiave con REF_AREA al secondo posto, stessa lunghezza delle chiavi comunali)
    "age": ("DF_DCAT_CENSAGRIC2020_AGE", "A.ITE1+IT..."),
    "gainful": ("DCAT_CENSAGRIC2020_GAIN", "A.ITE1+IT..."),
    "informatization": ("DCAT_CENSAGRIC2020_AGE_INF", "A.ITE1+IT...."),
    "innovation": ("DF_DCAT_CENSAGRIC2020_INV_ALL", "A.ITE1+IT..."),
    "genderHolder": ("DF_DCAT_CENSAGRIC2020_LABCAT_ALL", "A.ITE1+IT...."),
    "crops": ("DF_DCAT_CENSAGRIC2020_UA_CROPS_2", "A.ITE1+IT.ARU.."),
}
BASE2010 = "https://esploradati.istat.it/databrowser/DWL/censtatv5db/Agricoltura/"
CANDIDATES = (
    "DICA_CAPOAZ", "DICA_CONDUTT", "DICA_CONDUTTORE", "DICA_CONDUZ", "DICA_SESSO", "DICA_INFORMATIZ", "DICA_INFORMAT",
    "DICA_INFORMATIZZ", "DICA_INFORMATIZZAZ", "DICA_ATTCONN", "DICA_ATTCONNESSE", "DICA_ATTREMCONN", "DICA_ATTREM",
    "DICA_ALTREATT", "DICA_ATTIVITA", "DICA_MULTIFUNZ", "DICA_DIVERSIF", "DICA_NOTGEN", "DICA_FORMGIUR", "DICA_MANODOP",
    "DICA_INNOVAZ", "DICA_INVEST", "DICA_GIOVANI", "DICA_ETA", "DICA_PERSONE", "DICA_FORMAZ", "DICA_TIPOLOGIA",
)
TOWNS = ("046005", "046013", "046018", "046024", "046028", "046030", "046033")
AREAS = (*TOWNS, "ITE1", "IT", "ITE12")
MAX_BYTES = 1_600_000_000
BUDGET_S = 45 * 60


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _get(url: str, timeout: int = 300) -> bytes:
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


def sdmx2020() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for label, (flow, key) in FLOWS.items():
        item: dict[str, Any] = {}
        for url in (f"{SDMX}{flow}/{key}/IT1?format=csvfile", f"{SDMX}IT1,{flow},1.0/{key}/all?format=csvfile"):
            try:
                raw = _get(url)
                text = raw.decode("utf-8-sig")
                rows = list(csv.DictReader(io.StringIO(text)))
                item = {"url": url, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "rows": len(rows),
                        "csv": text if len(raw) < 3_000_000 else None}
                if not item["csv"]:
                    item["sample"] = rows[:200]
                break
            except Exception as exc:  # noqa: BLE001
                item.setdefault("errors", []).append(f"{url}: {type(exc).__name__}: {exc}"[:300])
        out[label] = item
    return out


def _listing() -> list[str]:
    try:
        html = _get(BASE2010, 60).decode("utf-8", "replace")
        return sorted(set(re.findall(r"(DICA_[A-Z0-9_]+)-data\.zip", html)))
    except Exception:  # noqa: BLE001
        return []


def _split(line: str) -> list[str]:
    sep = ";" if line.count(";") >= line.count("|") and line.count(";") >= line.count(",") else ("|" if line.count("|") > line.count(",") else ",")
    return [c.strip().strip('"') for c in line.rstrip("\r\n").split(sep)]


def _scan_member(z: zipfile.ZipFile, name: str, deadline: float) -> dict[str, Any]:
    res: dict[str, Any] = {"member": name, "bytes": z.getinfo(name).file_size}
    distinct: list[dict[str, int]] = []
    keep: list[list[str]] = []
    n = 0
    with z.open(name) as fh:
        wrapper = io.TextIOWrapper(fh, encoding="utf-8-sig", errors="replace")
        header = _split(next(wrapper))
        res["header"] = header
        distinct = [dict() for _ in header]
        for line in wrapper:
            n += 1
            cells = _split(line)
            if n <= 400_000 or cells[:1] and cells[0] in AREAS:
                for i, c in enumerate(cells[: len(header)]):
                    d = distinct[i]
                    if len(d) < 60 or c in d:
                        d[c] = d.get(c, 0) + 1
            if cells and cells[0] in AREAS and len(keep) < 6000:
                keep.append(cells)
            if n % 200_000 == 0 and time.monotonic() > deadline:
                res["truncated"] = True
                break
    res["rowsRead"] = n
    res["distinct"] = {header[i] if i < len(header) else str(i): dict(sorted(d.items(), key=lambda kv: -kv[1])[:60])
                       for i, d in enumerate(distinct)}
    res["areaRows"] = keep
    return res


def archives2010(start: float) -> dict[str, Any]:
    listed = _listing()
    names = list(dict.fromkeys([*listed, *CANDIDATES]))
    out: dict[str, Any] = {"listing": listed, "tried": names, "found": {}}
    for code in names:
        if time.monotonic() - start > BUDGET_S:
            out.setdefault("skippedForTime", []).append(code)
            continue
        url = f"{BASE2010}{code}-data.zip"
        tmp = Path(tempfile.mkdtemp(prefix=code))
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=900) as resp, (tmp / "a.zip").open("wb") as fh:
                size = 0
                while chunk := resp.read(1 << 20):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise RuntimeError("archivio oltre il limite della sonda")
                    fh.write(chunk)
            item: dict[str, Any] = {"url": url, "bytes": size}
            with zipfile.ZipFile(tmp / "a.zip") as z:
                item["members"] = [(i.filename, i.file_size) for i in z.infolist()][:30]
                deadline = time.monotonic() + 8 * 60
                item["scans"] = [_scan_member(z, i.filename, deadline) for i in z.infolist()
                                 if not i.is_dir() and i.file_size > 0][:3]
            out["found"][code] = item
        except urllib.error.HTTPError as exc:
            out.setdefault("missing", {})[code] = exc.code
        except Exception as exc:  # noqa: BLE001
            out.setdefault("errors", {})[code] = f"{type(exc).__name__}: {exc}"[:300]
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return out


def run() -> Path:
    start = time.monotonic()
    out = {"schemaVersion": 1, "createdAt": _now(), "note": "Sonda: non è un dato pubblicato.",
           "census2020": sdmx2020(), "census2010": archives2010(start)}
    path = ROOT / "data/source-probes/lotto13-agriculture.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    print(run())
