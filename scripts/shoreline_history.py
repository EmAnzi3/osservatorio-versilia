#!/usr/bin/env python3
"""Dinamica del litorale: periodi 2000–2006 e 2006–2020 per i quattro Comuni costieri.

Le tabelle dell'indicatore ISPRA sono solo regionali. I tratti di costa del Portale Coste ISPRA (Assetto
costiero 2006 e 2020, CC BY 4.0) portano il codice ISTAT del Comune (regione + Comune) e la dinamica rispetto
al rilievo precedente: nello strato 2006 `modifica_o` = 2000–2006, nello strato 2020 `modifica_2006_2020`.
Regola: costa naturale bassa (`tipo_costa` 1, «Bassa»), km = `Shape__Length` del tratto, classi Erosione /
Stabilità / Avanzamento (soglia ±5 m in entrambi i periodi), quota = km della classe / km delle tre classi.
La stessa regola sui tratti 2020 riproduce i km comunali 2006–2020 pubblicati (snapshot costa-mare-v123):
è il controllo che rende confrontabile il 2000–2006. Il 1950–2000 (strato 2000) usa la soglia di ±25 m e
resta fuori. La costa protetta non ha storico comunale: gli strati 2000 e 2006 non hanno le opere di difesa.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = "data/source-snapshots/ispra-dinamica-litoranea-comuni-2000-2020.json"
METRIC = "shorelineDynamics"
PROBE = "data/source-probes/lotto10-ispra-assetto-{year}.json"
BASELINE = "data/source-snapshots/costa-mare-v123.json"
FIELDS = {2006: "modifica_o", 2020: "modifica_2006_2020"}
PERIODS = {2006: "2000–2006", 2020: "2006–2020"}
TOWNS = {9046005: "046005", 9046013: "046013", 9046024: "046024", 9046033: "046033"}
CLASSES = {"Erosione": "erosion", "Stabilità": "stable", "Avanzamento": "advance"}
LABELS = {"erosion": "Erosione", "stable": "Stabile", "advance": "Avanzamento"}
RECORD_FIELDS = ["objectid", "codIstat", "tipoCosta", "descrizione", "dinamica", "lengthM"]
TOLERANCE_KM = 1e-6
SHARE_TOLERANCE = 1e-4  # punti percentuali: i km pubblicati sono arrotondati al millimetro
NOTE = ("Periodi 2000–2006 e 2006–2020 dai tratti di costa del Portale Coste ISPRA (strati Assetto costiero 2006 e 2020, "
        "codice ISTAT del Comune): costa naturale bassa, variazioni superiori a ±5 m in entrambi i periodi. Sui tratti "
        "2020 la stessa regola riproduce i km comunali 2006–2020 pubblicati. Il periodo 1950–2000 usa la soglia di ±25 m "
        "e non è confrontabile.")
DISPLAY_NOTE = ("Ogni punto è un periodo di rilievo, non un anno: 2000–2006 e 2006–2020, stessa soglia di ±5 m sulla costa "
                "naturale bassa (tratti del Portale Coste ISPRA). Il 1950–2000 usa la soglia di ±25 m e resta fuori.")


PROTECTED = "rigidDefenceProtectedCoast"
PROTECTED_NOTE = ("Storico comunale non disponibile alla fonte: le tabelle ISPRA della costa protetta (2000, 2006, 2020) sono "
                  "regionali e gli strati 2000 e 2006 del Portale Coste non contengono le opere di difesa.")


class ShorelineHistoryError(RuntimeError):
    pass


def _blob(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def records_from_probe(probe: dict[str, Any], year: int) -> list[list[Any]]:
    result = probe["result"]
    if "error" in result or result.get("year") != year:
        raise ShorelineHistoryError(f"sonda {year} assente o in errore")
    features = result["features"]
    if hashlib.sha256(_blob(features)).hexdigest() != result.get("featuresSha256") or len(features) != result.get("count"):
        raise ShorelineHistoryError(f"sonda {year}: tratti incompleti o modificati")
    out = []
    for f in features:
        a = f["attributes"]
        if a.get("cod_istat") not in TOWNS:
            raise ShorelineHistoryError(f"sonda {year}: Comune inatteso {a.get('cod_istat')}")
        out.append([a["objectid_1"], TOWNS[a["cod_istat"]], a["tipo_costa"], a["descrizion"], a[FIELDS[year]],
                    a["Shape__Length"]])
    return sorted(out)


def km_by_town(records: list[list[Any]]) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {code: {k: 0.0 for k in LABELS} for code in TOWNS.values()}
    for _oid, code, kind, desc, dyn, length in records:
        if kind == 1 and desc == "Bassa" and dyn in CLASSES:
            out[code][CLASSES[dyn]] += length / 1000
    return out


def shares(km: dict[str, float]) -> dict[str, float]:
    total = sum(km.values())
    if total <= 0:
        raise ShorelineHistoryError("nessun km di costa bassa classificata")
    return {k: v / total * 100 for k, v in km.items()}


def build_snapshot(probes: dict[int, dict[str, Any]], baseline: dict[str, Any], created_at: str) -> dict[str, Any]:
    layers = {}
    for year in PERIODS:
        records = records_from_probe(probes[year], year)
        layers[str(year)] = {"period": PERIODS[year], "url": probes[year]["result"]["url"], "field": FIELDS[year],
                             "probeFeaturesSha256": probes[year]["result"]["featuresSha256"], "records": records,
                             "recordsSha256": hashlib.sha256(_blob(records)).hexdigest()}
    published = baseline["shorelineDynamics2006_2020"]["towns"]
    rebuilt = km_by_town(layers["2020"]["records"])
    for code, town in published.items():
        for key in LABELS:
            if not math.isclose(rebuilt[code][key], town[f"{key}Km"], abs_tol=TOLERANCE_KM):
                raise ShorelineHistoryError(f"{town['name']} {key}: {rebuilt[code][key]} km ricostruiti, {town[f'{key}Km']} pubblicati")
    early = km_by_town(layers["2006"]["records"])
    for code in TOWNS.values():
        if sum(early[code].values()) <= 0:
            raise ShorelineHistoryError(f"{code}: nessun tratto classificato nel 2000–2006")
    return {"schemaVersion": 1, "years": [2006, 2020], "periods": PERIODS, "source": {
        "publisher": "ISPRA — Portale Coste", "license": "CC BY 4.0",
        "url": "https://sinacloud.isprambiente.it/portal/apps/sites/#/coste/pages/dati"},
        "recordFields": RECORD_FIELDS, "layers": layers,
        "rule": "Costa naturale bassa (tipo_costa 1, «Bassa»), km = Shape__Length, classi Erosione/Stabilità/Avanzamento; "
                "quota = km della classe / km delle tre classi del Comune.",
        "kilometres": {PERIODS[y]: km_by_town(layers[str(y)]["records"]) for y in PERIODS},
        "qualityGate": {"status": "PASS", "checks": [
            "tratti delle sonde integri (impronta e numero)",
            "2006–2020: km per Comune e classe = valori pubblicati (costa-mare-v123) entro 1 m",
            "2000–2006: ogni Comune costiero con costa bassa classificata"]},
        "createdAt": created_at}


def verified(snapshot: dict[str, Any]) -> dict[str, dict[str, dict[str, float]]]:
    """{periodo: {codice: {classe: km}}} ricalcolato dalle righe, dopo i controlli di integrità."""
    out = {}
    for year, period in PERIODS.items():
        layer = snapshot["layers"][str(year)]
        if hashlib.sha256(_blob(layer["records"])).hexdigest() != layer["recordsSha256"] or layer["period"] != period:
            raise ShorelineHistoryError(f"righe {period} modificate")
        out[period] = km_by_town(layer["records"])
    if snapshot.get("years") != [2006, 2020]:
        raise ShorelineHistoryError("periodi inattesi")
    return out


def component_series(snapshot: dict[str, Any]) -> dict[str, dict[str, dict[str, Any]]]:
    """{codice comunale: {etichetta della lettura: {years, values}}}."""
    km = verified(snapshot)
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for code in TOWNS.values():
        early, late = shares(km["2000–2006"][code]), shares(km["2006–2020"][code])
        out[code] = {LABELS[k]: {"years": [2006, 2020], "values": [early[k], late[k]]} for k in LABELS}
    return out


def apply(metrics: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    m = metrics[METRIC]
    if str(m["meta"]["year"]) != "2006–2020":
        raise ShorelineHistoryError(f"periodo pubblicato {m['meta']['year']}, atteso 2006–2020")
    series = component_series(snapshot)
    for row in m["rows"]:
        if row.get("notApplicable"):
            continue
        code = row["code"]
        if code not in series:
            raise ShorelineHistoryError(f"{row['town']}: Comune costiero senza serie")
        parts = {p["key"]: p for p in row["parts"]}
        for key, label in LABELS.items():
            got = series[code][label]["values"][1]
            if not isinstance(parts[key].get("value"), (int, float)) or not math.isclose(got, parts[key]["value"], abs_tol=SHARE_TOLERANCE):
                raise ShorelineHistoryError(f"{row['town']} {label}: 2006–2020 ricalcolato {got}, pubblicato {parts[key].get('value')}")
        # il punto 2006–2020 è il valore pubblicato (coincide con il ricalcolo entro SHARE_TOLERANCE)
        row["componentSeries"] = {label: {"years": [2006, 2020], "values": [series[code][label]["values"][0], parts[key]["value"]]}
                                  for key, label in LABELS.items()}
    m["meta"].setdefault("sourceMeta", {})["historySnapshot"] = path
    m["meta"]["historySource"] = "ISPRA — Portale Coste, tratti di costa 2006 e 2020"
    m["meta"]["historyPeriodLabels"] = {str(y): p for y, p in PERIODS.items()}
    m["method"]["historyNote"] = NOTE
    m["historyPresentation"] = {"note": DISPLAY_NOTE}
    if PROTECTED in metrics:
        metrics[PROTECTED]["method"]["historyNote"] = PROTECTED_NOTE


def main() -> None:
    import time

    probes = {y: json.loads((ROOT / PROBE.format(year=y)).read_text(encoding="utf-8")) for y in PERIODS}
    baseline = json.loads((ROOT / BASELINE).read_text(encoding="utf-8"))
    snap = build_snapshot(probes, baseline, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    (ROOT / SNAPSHOT).write_text(json.dumps(snap, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Dinamica del litorale: snapshot {SNAPSHOT} ({sum(len(l['records']) for l in snap['layers'].values())} tratti)")


if __name__ == "__main__":
    main()
