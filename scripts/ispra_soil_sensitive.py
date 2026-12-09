#!/usr/bin/env python3
"""Suolo consumato in aree protette ed entro 150 m dai corpi idrici (modulo di `materialize_closure_benchmarks`).

Dallo snapshot `ispra-suolo-aree-sensibili-2025.json` (aggiornatore `ispra-soil-sensitive`, banca dati DICSIT
dell'edizione ISPRA 2026) aggiunge a «Suolo consumato» quattro letture: ettari e quota del suolo consumato nelle aree
protette EUAP ed entro 150 m dai corpi idrici, serie 2006–2025. Il confronto passa a `byPart`: quota del territorio
(come prima) e le due quote del suolo consumato per Toscana e Italia.
"""
from __future__ import annotations

from typing import Any

SNAPSHOT = "data/source-snapshots/ispra-suolo-aree-sensibili-2025.json"
METRIC = "landUse"
TOL = 0.005
VIEWS = [
    ("protectedShare", "In aree protette · quota", "Suolo consumato in aree protette (% del suolo consumato)", "protectedAreasHa", "percent"),
    ("protectedHa", "In aree protette · ettari", "Suolo consumato in aree protette", "protectedAreasHa", "hectares"),
    ("waterShare", "Entro 150 m dall'acqua · quota", "Suolo consumato entro 150 m dai corpi idrici (% del suolo consumato)", "waterBuffer150mHa", "percent"),
    ("waterHa", "Entro 150 m dall'acqua · ettari", "Suolo consumato entro 150 m dai corpi idrici", "waterBuffer150mHa", "hectares"),
]


def _value(rows: dict, field: str, unit: str) -> float:
    return rows[field] / rows["consumedHa"] * 100 if unit == "percent" else rows[field]


def apply(metric: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    years = [int(y) for y in snapshot["years"]]
    if years != list(metric["years"]):
        raise RuntimeError(f"ISPRA aree sensibili: annualità {years} diverse da {metric['years']}")
    by_code = {v["code"]: (town, v["rows"]) for town, v in snapshot["municipalities"].items()}
    sums = {str(y): {"consumedHa": 0.0, "protectedAreasHa": 0.0, "waterBuffer150mHa": 0.0} for y in years}
    for row in metric["rows"]:
        town, rows = by_code[row["code"]]
        published = row["seriesByView"]["hectares"]["values"]
        for i, y in enumerate(years):
            if abs(rows[str(y)]["consumedHa"] - published[i]) > TOL:
                raise RuntimeError(f"ISPRA aree sensibili: {town} {y} {rows[str(y)]['consumedHa']} invece di {published[i]}")
            for k in sums[str(y)]:
                sums[str(y)][k] += rows[str(y)][k]
        last = rows[str(years[-1])]
        for key, selector, label, field, unit in VIEWS:
            row["parts"].append({"key": key, "label": label, "selectorLabel": selector, "value": _value(last, field, unit), "unit": unit})
            row["seriesByView"][key] = {"years": years, "values": [_value(rows[str(y)], field, unit) for y in years]}
    agg = metric["aggregate"]
    for key, selector, label, field, unit in VIEWS:
        agg["parts"].append({"key": key, "label": label, "selectorLabel": selector, "value": _value(sums[str(years[-1])], field, unit), "unit": unit})
        agg["seriesByView"][key] = {"years": years, "values": [_value(sums[str(y)], field, unit) for y in years]}
    b = metric["meta"]["benchmark"]
    sb = snapshot["benchmark"]
    if sb["year"] != str(years[-1]) or b.get("year") != sb["year"]:
        raise RuntimeError("ISPRA aree sensibili: anno del confronto diverso")
    byp = {"percent": {"label": "Suolo consumato · % del territorio", "unit": "percent", "tuscany": b["tuscany"], "italy": b["italy"],
                       "versilia": next(p["value"] for p in agg["parts"] if p["key"] == "percent"), "townPart": "percent"}}
    for key, selector, label, field, unit in VIEWS:
        if unit != "percent":
            continue
        byp[key] = {"label": label, "unit": "percent",
                    "tuscany": sb["tuscany"][field] / sb["tuscany"]["consumedHa"] * 100,
                    "italy": sb["italy"][field] / sb["italy"]["consumedHa"] * 100,
                    "versilia": _value(sums[sb["year"]], field, unit), "townPart": key,
                    "versiliaNote": "Quota Versilia = Σ suolo consumato nella zona / Σ suolo consumato dei sette Comuni; Toscana e Italia con la stessa regola."}
    b["byPart"] = byp
    b["defaultPart"] = "percent"
    b["note"] = ((b.get("note") or "").strip() + f" Aree protette e fascia di 150 m dai corpi idrici: quota del suolo consumato, "
                 f"Toscana ({sb['tuscany']['municipalities']} Comuni) e Italia ({sb['italy']['municipalities']} Comuni) come somma "
                 f"dei Comuni della banca dati DICSIT (SNPA), stessa edizione.").strip()
    method = metric.setdefault("method", {})
    method["caveat"] = (method.get("caveat", "") + " Aree protette: elenco ufficiale EUAP (parchi e riserve), non i siti Natura 2000. "
                        "Corpi idrici: fascia di 150 m dai corpi idrici permanenti (fiumi e laghi) definita da ISPRA. Le due letture si sovrappongono "
                        "e non si sommano.").strip()
    metric["meta"].setdefault("sourceMeta", {})["sensitiveAreasSnapshot"] = path
