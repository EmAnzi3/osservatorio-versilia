#!/usr/bin/env python3
"""Confronto Toscana/Italia dei profili agricoli del censimento 2020 (lotto 13).

`compose()` costruisce `data/source-snapshots/istat-agricoltura-confronto-2020.json` soltanto da file già nel
repository, tutti scaricati dal bot sui runner GitHub:
- `istat-agricoltura-ii-benchmark-2020.json` (`update_source_data.py lotto13-agri`): per capi azienda fino a 40 anni,
  aziende con conduttrice donna, informatizzazione e investimenti in innovazione la combinazione di dimensioni che
  riproduce numeratore e denominatore dei sette Comuni è univoca anche per ITE1 e IT (esito PASS);
- attività connesse: il numeratore (DCAT_CENSAGRIC2020_GAIN, HO_GAIN, tutte le attività) è univoco; il denominatore
  dei Comuni («aziende agricole», 959 in Versilia) coincide 7/7 con le aziende per centro aziendale del dataflow
  DF_DCAT_CENSAGRIC2020_SURF_ALL (HO) dello snapshot del territorio, e per Toscana e Italia si usa lo stesso dato
  già acquisito per il confronto del numero di aziende (`a3-istat-agriculture-benchmark-2020.json`, controllo sui
  totali ufficiali PASS);
- colture: superficie per coltura e SAU localizzata (DF_DCAT_CENSAGRIC2020_UA_CROPS_2, ARU, zona altimetrica totale)
  dalla sonda del lotto 13 per ITE1 e IT, e dallo snapshot del territorio per i sette Comuni. Il confronto usa la
  quota sulla SAU (decisione di Ema, 7/12/2026): la scheda resta in ettari.

In build (`materialize_closure_benchmarks.py`) `apply_benchmark` aggiunge `meta.benchmark.byPart` con una voce per
lettura (`part-N`, nell'ordine delle letture della scheda).
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = "data/source-snapshots/istat-agricoltura-confronto-{year}.json"
METRICS = ("agriculturalDiversificationAndModernization", "agriculturalRenewalAndLeadership", "cropProfile")
RELEASE_ONLY = METRICS[:2]  # overlay Agricoltura II: assenti nelle build CI senza OV_RELEASE_BUILD
RULES = ROOT / "data/source-snapshots/istat-agricoltura-ii-benchmark-2020.json"
TOWN_SNAPSHOT = ROOT / "data/source-snapshots/istat-agricoltura-ii-2020.json"
FARMS = ROOT / "data/source-snapshots/a3-istat-agriculture-benchmark-2020.json"
TERRITORY = ROOT / "data/source-snapshots/istat-agricoltura-territorio-2020.json"
PROBE = ROOT / "data/source-probes/lotto13-agriculture.json"
SOURCE = "Istat — 7° Censimento generale dell’agricoltura 2020"
SOURCE_URL = "https://www.istat.it/statistiche-per-temi/censimenti/agricoltura/7-censimento-generale/risultati/"
TOWNS = ("046005", "046013", "046018", "046024", "046028", "046030", "046033")
RULE_PARTS = ("youngManagers", "femaleHolders", "informatization", "innovation")
CROPS = ("ARLAND", "OLIVOOILTR", "OLIVTTR", "VINEY", "PGRAPM")
AREAS = {"ITE1": "tuscany", "IT": "italy"}


class AgriBenchmarkError(RuntimeError):
    pass


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _it(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def _ratio(num: float, den: float) -> dict[str, float]:
    return {"numerator": num, "denominator": den, "value": num / den * 100}


def compose() -> dict[str, Any]:
    rules, towns = _read(RULES), _read(TOWN_SNAPSHOT)["towns"]
    farms, territory = _read(FARMS), _read(TERRITORY)["towns"]
    checks: list[str] = []
    parts: dict[str, Any] = {}
    for part in RULE_PARTS:
        res = rules["parts"][part]
        if res.get("status") != "PASS":
            raise AgriBenchmarkError(f"{part}: regola non univoca sui sette Comuni")
        parts[part] = {AREAS[a]: _ratio(res["areas"][a]["numerator"], res["areas"][a]["denominator"]) for a in AREAS}
        parts[part]["rule"] = rules["parts"][part]["candidates"]["numerator"][0]["key"]
    checks.append("4 letture: combinazione univoca sui sette Comuni, stessi valori per ITE1 e IT")

    nums = rules["parts"]["connectedActivities"]["candidates"]["numerator"]
    if len(nums) != 1 or nums[0]["key"] != ["gainful", {"DATA_TYPE": "HO_GAIN", "GAINFUL_ACTIVITIES": "ALL"}]:
        raise AgriBenchmarkError("attività connesse: numeratore non univoco")
    mismatch = [c for c in TOWNS if territory[c]["farms"] != towns[c]["connectedActivities"]["denominator"]]
    if mismatch:
        raise AgriBenchmarkError(f"attività connesse: denominatore diverso dalle aziende SURF_ALL in {mismatch}")
    if farms["qualityGate"]["status"] != "PASS":
        raise AgriBenchmarkError("aziende Toscana/Italia: controllo di qualità non superato")
    parts["connectedActivities"] = {
        AREAS[a]: _ratio(nums[0]["areas"][a], farms["components"][AREAS[a]]["farms"]) for a in AREAS}
    parts["connectedActivities"]["rule"] = nums[0]["key"]
    parts["connectedActivities"]["denominatorRule"] = "DF_DCAT_CENSAGRIC2020_SURF_ALL HO (aziende per centro aziendale)"
    checks.append("attività connesse: denominatore dei Comuni = aziende SURF_ALL 7/7; Toscana e Italia dallo snapshot "
                  "del numero di aziende (gate PASS)")

    probe = _read(PROBE)["census2020"]["crops"]
    cells = {(r["REF_AREA"], r["TYPE_OF_CROP"]): float(r["OBS_VALUE"]) for r in csv.DictReader(io.StringIO(probe["csv"]))
             if r["DATA_TYPE"] == "ARU" and r["ALTIMETRIC_ZONE"] == "TOT" and r["OBS_VALUE"]}
    crops: dict[str, Any] = {}
    for crop in CROPS:
        entry: dict[str, Any] = {}
        for area, name in AREAS.items():
            entry[name] = {"cropHa": cells[(area, crop)], "sauHa": cells[(area, "ALL")],
                           "value": cells[(area, crop)] / cells[(area, "ALL")] * 100}
        with_data = [c for c in TOWNS if territory[c]["cropsHa"].get(crop) is not None]
        crop_ha = sum(territory[c]["cropsHa"][crop] for c in with_data)
        sau_ha = sum(territory[c]["sauLocalizedHa"] for c in with_data)
        entry["versilia"] = {"cropHa": round(crop_ha, 2), "sauHa": round(sau_ha, 2), "value": crop_ha / sau_ha * 100,
                             "coverage": f"{len(with_data)}/{len(TOWNS)}"}
        crops[crop] = entry
    for name in AREAS.values():
        total = sum(crops[c][name]["value"] for c in CROPS)
        if not 0 < total <= 100:
            raise AgriBenchmarkError(f"colture {name}: somma delle quote {total}")
    checks.append("colture: quote positive, somma delle cinque colture ≤ 100% della SAU per Toscana e Italia")
    return {"schemaVersion": 1, "source": SOURCE, "sourceUrl": SOURCE_URL, "year": "2020",
            "inputs": {"rules": str(RULES.relative_to(ROOT)), "farms": str(FARMS.relative_to(ROOT)),
                       "territory": str(TERRITORY.relative_to(ROOT)), "crops": probe["url"], "cropsSha256": probe["sha256"]},
            "parts": parts, "crops": crops, "qualityGate": {"status": "PASS", "checks": checks}}


def _entries(key: str, metric: dict[str, Any], snap: dict[str, Any]) -> tuple[dict[str, Any], str]:
    agg = metric["aggregate"]["parts"]
    if key == "cropProfile":
        out = {}
        for index, part in enumerate(agg):
            c = snap["crops"][part["key"]]
            v = c["versilia"]
            partial = "" if v["coverage"] == "7/7" else (f" Copertura {v['coverage']}: quota sui soli Comuni con il dato "
                                                         "(una riga assente non è uno zero).")
            out[f"part-{index}"] = {
                "label": f"{part['label']} · quota sulla SAU", "unit": "percent", "tuscany": c["tuscany"]["value"],
                "italy": c["italy"]["value"], "versilia": v["value"],
                "versiliaNote": f"{_it(v['cropHa'], 2)} ha su {_it(v['sauHa'], 2)} ha di SAU localizzata.{partial}"}
        note = ("Quota della coltura sulla SAU localizzata (terreni nel territorio), stesso dataflow dei Comuni. La scheda "
                "mostra gli ettari; il confronto usa la quota perché gli ettari di Toscana e Italia non sono confrontabili "
                f"con quelli di un territorio. SAU localizzata: Toscana {_it(snap['crops']['ARLAND']['tuscany']['sauHa'])} ha, "
                f"Italia {_it(snap['crops']['ARLAND']['italy']['sauHa'])} ha.")
        return out, note
    out = {}
    for index, part in enumerate(agg):
        p = snap["parts"][part["key"]]
        out[f"part-{index}"] = {
            "label": part["label"], "unit": "percent", "tuscany": p["tuscany"]["value"], "italy": p["italy"]["value"],
            "versilia": part["value"], "townPart": part["key"],
            "versiliaNote": f"{part['numerator']} su {part['denominator']}: {part['aggregation']}"}
    note = ("Toscana e Italia con lo stesso dataflow, le stesse dimensioni e lo stesso universo dei Comuni (regola "
            "verificata sui numeratori e denominatori pubblicati dei sette Comuni).")
    return out, note


def apply_benchmark(key: str, metric: dict[str, Any], snap: dict[str, Any], path: str) -> None:
    entries, note = _entries(key, metric, snap)
    first = entries["part-0"]
    metric["meta"]["benchmark"] = {
        "year": snap["year"], "tuscany": first["tuscany"], "italy": first["italy"], "unit": "percent", "source": SOURCE,
        "url": SOURCE_URL, "sourceSnapshot": path, "defaultPart": "part-0", "byPart": entries, "note": note}


if __name__ == "__main__":
    out = ROOT / BENCHMARK.format(year="2020")
    out.write_text(json.dumps(compose(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(out)
