#!/usr/bin/env python3
"""Confronto Toscana/Italia dell'Indice di Boscosità (Foreste in Comune 2026, foglio NAZIONALE).

Stesso file del valore pubblicato: per ogni Comune italiano superficie comunale e superficie forestale (ha, Carta
Forestale d'Italia / SINFor). Toscana e Italia = Σ ha forestali / Σ ha comunali × 100, stessa regola dell'aggregato
Versilia. I sette indici comunali del file devono coincidere con quelli pubblicati.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import math
import re
from typing import Any, Callable

PAGE = "https://uncem.it/il-rapporto-foreste-in-comune-presentato-a-marcetelli-con-pefc-uncem-legambiente-caire/"
LINK = re.compile(r'href="([^"]*Foreste-in-Comune-TUTTI-I-DATI[^"]*\.xlsx)"', re.I)
BENCHMARK = "data/source-snapshots/foreste-in-comune-benchmark-2026.json"
METRIC = "forestCoverIndex"
METRICS = (METRIC,)
TOWNS = ("046005", "046013", "046018", "046024", "046028", "046030", "046033")
HEAD = ("PRO_COM", "(PRO_COM)", "COMUNE", "PROVINCIA", "REGIONE")


class ForestError(RuntimeError):
    pass


def parse(raw: bytes) -> list[dict[str, Any]]:
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)["NAZIONALE"]
    rows = ws.iter_rows(values_only=True)
    head = [str(c or "").strip() for c in next(rows)]
    if tuple(head[:5]) != HEAD:
        raise ForestError(f"intestazione inattesa {head[:5]}")
    col = {name: head.index(name) for name in ("PRO_COM", "REGIONE", "AREA_COM.(HA)", "SUP.FOR.COM.(HA)", "IND.BOS.(%)")}
    out, seen, missing, incoherent = [], set(), [], []
    for r in rows:
        if r is None or r[col["PRO_COM"]] in (None, ""):
            continue
        code = f"{int(r[col['PRO_COM']]):06d}"
        if code in seen:
            raise ForestError(f"Comune {code} ripetuto")
        seen.add(code)
        values = [r[col[k]] for k in ("AREA_COM.(HA)", "SUP.FOR.COM.(HA)", "IND.BOS.(%)")]
        if any(v in (None, "") for v in values):
            missing.append(code)
            continue
        area, forest, index = (float(r[col[k]]) for k in ("AREA_COM.(HA)", "SUP.FOR.COM.(HA)", "IND.BOS.(%)"))
        if area <= 0 or forest < 0 or forest > area * 1.0001:
            incoherent.append(code)
            continue
        out.append({"code": code, "region": str(r[col["REGIONE"]]).strip(), "area": area, "forest": forest, "index": index})
    # Righe senza superfici o con superficie forestale oltre quella comunale: escluse dal calcolo e
    # registrate; oltre l'1% il file non è usabile. La Toscana deve restare completa (273 Comuni).
    if len(missing) + len(incoherent) > len(seen) // 100:
        raise ForestError(f"{len(missing)} Comuni senza superfici e {len(incoherent)} incoerenti su {len(seen)}")
    parse.missing, parse.incoherent = missing, incoherent
    return out


def build_snapshot(fetch: Callable[[str], bytes], published: dict[str, float]) -> dict[str, Any]:
    page = fetch(PAGE).decode("utf-8", "replace")
    links = sorted(set(LINK.findall(page)))
    if len(links) != 1:
        raise ForestError(f"file «TUTTI I DATI» non univoco: {links}")
    raw = fetch(links[0])
    rows = parse(raw)
    by = {r["code"]: r for r in rows}
    for code in TOWNS:
        if code not in by or not math.isclose(by[code]["index"], published[code], rel_tol=0, abs_tol=5e-4):
            raise ForestError(f"{code}: indice del file {by.get(code, {}).get('index')} diverso dal pubblicato {published[code]}")
    tus = [r for r in rows if r["region"] == "Toscana"]
    if len(tus) != 273:
        raise ForestError(f"Toscana con {len(tus)} Comuni, attesi 273")
    agg = lambda rs: {"municipalities": len(rs), "forestHa": sum(r["forest"] for r in rs), "areaHa": sum(r["area"] for r in rs),
                      "value": sum(r["forest"] for r in rs) / sum(r["area"] for r in rs) * 100}
    return {
        "schemaVersion": 1, "metric": METRIC, "townIndex": {c: by[c]["index"] for c in TOWNS},
        "tuscany": agg(tus), "italy": {**agg(rows), "excludedWithoutData": parse.missing, "excludedIncoherent": parse.incoherent},
        "source": {"page": PAGE, "url": links[0], "sha256": hashlib.sha256(raw).hexdigest(), "sheet": "NAZIONALE"},
        "rule": "Σ superficie forestale / Σ superficie comunale × 100 sui Comuni del territorio (foglio NAZIONALE).",
        "qualityGate": {"status": "PASS", "checks": ["7/7 indici comunali identici al pubblicato", "Toscana 273/273 Comuni"]},
        "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


SOURCE = "data/source-snapshots/foreste-in-comune-v136.json"


def published(snapshot: dict[str, Any]) -> dict[str, float]:
    """Indici comunali dello snapshot da cui si materializza l'indicatore pubblicato."""
    return {v["istatCode"]: v["forestCoverPct"] for v in snapshot["municipalities"].values()}


def apply_benchmark(key: str, metric: dict[str, Any], snap: dict[str, Any], path: str) -> None:
    for row in metric["rows"]:
        if not math.isclose(row["value"], snap["townIndex"][row["code"]], rel_tol=0, abs_tol=5e-4):
            raise ForestError(f"{row['town']}: indice pubblicato diverso dal file del confronto")
    t, i = snap["tuscany"], snap["italy"]
    metric["meta"]["benchmark"] = {
        "year": str(metric["meta"]["year"]), "tuscany": t["value"], "italy": i["value"], "sourceSnapshot": path,
        "source": "Foreste in Comune 2026 (PEFC, UNCEM, Legambiente, CAIRE) su Carta Forestale d'Italia / SINFor", "url": snap["source"]["page"],
        "note": (f"Superficie forestale su superficie comunale di tutti i Comuni del territorio, come l'aggregato Versilia: "
                 f"Toscana {t['municipalities']} Comuni, Italia {i['municipalities']}."),
    }
