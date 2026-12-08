#!/usr/bin/env python3
"""Classi delle superfici artificiali UCS in «Uso e copertura del suolo» (modulo di `materialize_closure_benchmarks`).

Dallo snapshot `ucs-artificiali-2007-2019.json` (aggiornatore `ucs-artificial`) aggiunge al profilo
`landCoverProfile` le classi di terzo livello del gruppo 1 come categorie di livello «artificial»: per ogni Comune e
per la Versilia ettari, quota sulla superficie UCS (come le altre categorie) e quota sul totale artificializzato
(«% del costruito»), con il confronto Toscana per entrambe le letture. Il verde urbano UCS (classe 141) esisteva già
come dettaglio: diventa una delle classi artificiali, con la stessa chiave.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = "data/source-snapshots/ucs-artificiali-2007-2019.json"
METRIC = "landCoverProfile"
TUSCANY = "data/source-snapshots/territorio-toscana-benchmark-2026.json"
TOL = 0.01
# chiave nello snapshot → chiave della categoria nel profilo
CLASSES = [("residential", "built_residential"), ("industrial_commercial", "built_industrial"),
           ("road_rail", "built_road_rail"), ("ports", "built_ports"), ("extraction", "built_extraction"),
           ("dumps", "built_dumps"), ("construction", "built_construction"), ("urban_green", "urban_green_cartographic"),
           ("sport_leisure", "built_sport")]
SHORT = {"residential": "Residenziale", "industrial_commercial": "Industriale e commerciale",
         "road_rail": "Strade e ferrovie", "ports": "Porti", "extraction": "Aree estrattive",
         "dumps": "Discariche e depositi", "construction": "Cantieri", "urban_green": "Verde urbano UCS",
         "sport_leisure": "Aree sportive e ricreative"}
CAVEATS = {"residential": "Tessuto urbano continuo e discontinuo (classi 111 e 112): comprende edifici, cortili e viabilità interna.",
           "road_rail": "Classe 122: reti stradali e ferroviarie con le aree accessorie, non la sola carreggiata.",
           "construction": "Classe 133: aree in trasformazione alla data della foto aerea.",
           "urban_green": "Classe cartografica UCS: non equivale alla dotazione di verde pubblico fruibile."}


def _pct(values: list[float], totals: list[float]) -> list[float]:
    return [v / t * 100 if t else None for v, t in zip(values, totals)]


def apply(metric: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    years = [int(y) for y in snapshot["years"]]
    if years != list(metric.get("landCoverYears") or []):
        raise RuntimeError(f"UCS artificiali: annualità {years} diverse dal profilo {metric.get('landCoverYears')}")
    by_code = {v["code"]: (town, v) for town, v in snapshot["municipalities"].items()}
    art_total = {str(y): 0.0 for y in years}
    agg = {k: [0.0] * len(years) for k, _ in CLASSES}
    for row in metric["rows"]:
        town, snap = by_code[row["code"]]
        art = row["coverSeries"]["artificialized"]["ha"]
        for i, y in enumerate(years):
            got = snap["rows"][str(y)]
            if abs(got["artificialized"] - art[i]) > TOL:
                raise RuntimeError(f"UCS artificiali: {town} {y} artificializzato {got['artificialized']} invece di {art[i]}")
            art_total[str(y)] += got["artificialized"]
        totals = [h / p * 100 for h, p in zip(art, row["coverSeries"]["artificialized"]["pct"])]
        for src, key in CLASSES:
            ha = [snap["rows"][str(y)][src] for y in years]
            row["coverSeries"][key] = {"years": years, "ha": ha, "pct": _pct(ha, totals), "builtPct": _pct(ha, art)}
            agg[src] = [a + b for a, b in zip(agg[src], ha)]
    a_series = metric["aggregate"]["coverSeries"]
    v_art = a_series["artificialized"]["ha"]
    v_tot = [h / p * 100 for h, p in zip(v_art, a_series["artificialized"]["pct"])]
    for src, key in CLASSES:
        a_series[key] = {"years": years, "ha": agg[src], "pct": _pct(agg[src], v_tot), "builtPct": _pct(agg[src], v_art)}
    tus = snapshot["tuscany"]["rows"]
    lc = json.loads((ROOT / TUSCANY).read_text(encoding="utf-8"))["tuscany"]["landCover"]
    t_total = lc["totalHa"]
    for y in years:
        want = lc["hectares"][str(y)]["artificialized"] if isinstance(lc["hectares"][str(y)], dict) else None
        if want is not None and abs(tus[str(y)]["artificialized"] - want) > TOL:
            raise RuntimeError(f"UCS artificiali: Toscana {y} {tus[str(y)]['artificialized']} invece di {want}")
    defs = [d for d in metric["categoryDefinitions"] if d["key"] != "urban_green_cartographic"]
    classes = {c["key"]: c for c in snapshot["classes"]}
    byp = metric["meta"]["benchmark"].setdefault("byPart", {})
    for src, key in CLASSES:
        c = classes[src]
        d = {"key": key, "label": c["label"], "shortLabel": SHORT[src], "level": "artificial", "ucs": c["ucs"],
             "parent": "artificialized"}
        if src in CAVEATS:
            d["caveat"] = CAVEATS[src]
        defs.append(d)
        ys = [str(y) for y in years]
        v_pct, v_built = a_series[key]["pct"], a_series[key]["builtPct"]
        byp[key] = {"label": SHORT[src], "unit": "percent", "tuscany": tus["2019"][src] / t_total * 100,
                    "versilia": v_pct[-1], "tuscanyByYear": {y: tus[y][src] / t_total * 100 for y in ys},
                    "versiliaByYear": dict(zip(ys, v_pct))}
        byp[f"{key}:built"] = {"label": f"{SHORT[src]} sul costruito", "unit": "percent",
                               "tuscany": tus["2019"][src] / tus["2019"]["artificialized"] * 100, "versilia": v_built[-1],
                               "tuscanyByYear": {y: tus[y][src] / tus[y]["artificialized"] * 100 for y in ys},
                               "versiliaByYear": dict(zip(ys, v_built)),
                               "versiliaNote": "Quota sul costruito = Σ ettari della classe / Σ ettari artificializzati dei sette Comuni (Toscana: stessa regola su tutto l'archivio regionale)."}
    metric["categoryDefinitions"] = defs
    method = metric.setdefault("method", {})
    method["caveat"] = (method.get("caveat", "") + " Superfici artificiali per uso: classi di terzo livello del gruppo 1 UCS; "
                        "la lettura «% del costruito» divide per il territorio artificializzato dello stesso anno e le classi sommano al 100%. "
                        "Superficie artificializzata UCS ≠ suolo consumato ISPRA ≠ suolo impermeabilizzato.").strip()
    sm = metric["meta"].setdefault("sourceMeta", {})
    sm["artificialClassesSnapshot"] = path
