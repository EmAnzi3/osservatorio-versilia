#!/usr/bin/env python3
"""Confronto Toscana/Italia della pericolosità idraulica e da frana (ISPRA IdroGEO, API pubblica degli indicatori).

L'API di IdroGEO (`/api/pir/comuni/<codice>`, `/api/pir/regioni/9`, `/api/pir/italia`) dà per ogni ambito gli stessi
campi delle righe comunali pubblicate: superficie e residenti negli scenari idraulici P3/P2/P1 (residenti Istat 2011)
e nelle classi di frana P4/P3/P2/P1/AA e P3+P4 (residenti Istat 2021). Per i sette Comuni i campi devono coincidere
con quelli pubblicati; Toscana e Italia usano le quote calcolate come per i Comuni (residenti esposti / residenti).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from typing import Any, Callable

API = "https://idrogeo.isprambiente.it/api/pir/"
BENCHMARK = "data/source-snapshots/ispra-idrogeo-benchmark-2026.json"
METRICS = ("floodExposure", "landslideExposure")
TOWNS = ("046005", "046013", "046018", "046024", "046028", "046030", "046033")
# parte pubblicata -> (campo superficie km², campo residenti esposti)
FIELDS = {
    "floodExposure": {"P3": ("ar_id_p3", "pop_idr_p3"), "P2": ("ar_id_p2", "pop_idr_p2"), "P1": ("ar_id_p1", "pop_idr_p1")},
    "landslideExposure": {"P3+P4": ("ar_fr_p3p4", "popfr_p3p4"), "P4": ("ar_fr_p4", "pop_fr_p4"), "P3": ("ar_fr_p3", "pop_fr_p3"),
                          "P2": ("ar_fr_p2", "pop_fr_p2"), "P1": ("ar_fr_p1", "pop_fr_p1"), "AA": ("ar_fr_aa", "pop_fr_aa")},
}
POPULATION = {"floodExposure": ("pop_res011", 2011), "landslideExposure": ("pop_res021", 2021)}


class IdrogeoError(RuntimeError):
    pass


def shares(record: dict[str, Any], key: str) -> dict[str, Any]:
    pop_field = POPULATION[key][0]
    pop, area = record[pop_field], record["ar_kmq"]
    if not pop or not area:
        raise IdrogeoError(f"{record.get('nome')}: residenti o superficie nulli")
    out = {"population": pop, "areaKm2": area, "parts": {}}
    for part, (a, p) in FIELDS[key].items():
        out["parts"][part] = {"areaKm2": record[a], "residents": record[p], "residentsPct": record[p] / pop * 100,
                              "areaPct": record[a] / area * 100}
    return out


HAZARD = "data/source-snapshots/fragilita-comunale-v133.json"
KIND = {"floodExposure": "flood", "landslideExposure": "landslide"}


def check_town(published: dict[str, Any], record: dict[str, Any], key: str, town: str) -> None:
    """`published` è la voce del Comune nello snapshot da cui si materializzano le righe pubblicate."""
    pop = published[f"population{POPULATION[key][1]}"]
    if pop != record[POPULATION[key][0]] or abs(published["municipalAreaKm2"] - record["ar_kmq"]) > 5e-4:
        raise IdrogeoError(f"{town} {key}: residenti o superficie diversi dal pubblicato")
    for part, item in published[KIND[key]].items():
        a, p = FIELDS[key][part]
        if item["residents"] != record[p] or abs(item["areaKm2"] - record[a]) > 5e-4:
            raise IdrogeoError(f"{town} {key} {part}: valori diversi dal pubblicato")


def build_snapshot(fetch: Callable[[str], bytes], hazard: dict[str, Any]) -> dict[str, Any]:
    raw, records = {}, {}
    for scope, path in [("tuscany", "regioni/9"), ("italy", "italia")] + [(c, f"comuni/{int(c)}") for c in TOWNS]:
        body = fetch(API + path)
        raw[scope] = {"url": API + path, "sha256": hashlib.sha256(body).hexdigest()}
        records[scope] = json.loads(body)
    if records["tuscany"].get("nome") != "Toscana" or records["italy"].get("nome") != "Italia":
        raise IdrogeoError("ambiti regionale o nazionale inattesi")
    codes = {v["code"]: town for town, v in hazard["istatByTown"].items()}
    towns = {}
    for code in TOWNS:
        town = codes[code]
        for key in METRICS:
            check_town(hazard["hazardsByTown"][town], records[code], key, town)
        towns[code] = {k: shares(records[code], k) for k in METRICS}
    out = {"schemaVersion": 1, "towns": towns,
           "indicators": {k: {"tuscany": shares(records["tuscany"], k), "italy": shares(records["italy"], k),
                              "populationReference": POPULATION[k][1]} for k in METRICS},
           "source": {"api": API, "responses": raw},
           "qualityGate": {"status": "PASS", "checks": ["7/7 Comuni: residenti, superfici e campi per scenario identici al pubblicato"]},
           "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    return out


def apply_benchmark(key: str, metric: dict[str, Any], snap: dict[str, Any], path: str) -> None:
    for row in metric["rows"]:
        mine = snap["towns"][row["code"]][key]
        if row["populationBase"] != mine["population"] or any(p["residents"] != mine["parts"][p["key"]]["residents"] for p in row["parts"]):
            raise IdrogeoError(f"{key} {row['town']}: righe pubblicate diverse dai campi IdroGEO del confronto")
    block = snap["indicators"][key]
    order = [p["key"] for p in metric["rows"][0]["parts"]]
    default = metric["meta"]["defaultScenario"]
    t, i = block["tuscany"]["parts"], block["italy"]["parts"]
    ref = block["populationReference"]
    metric["meta"]["benchmark"] = {
        "year": str(metric["meta"]["year"]), "tuscany": t[default]["residentsPct"], "italy": i[default]["residentsPct"],
        "sourceSnapshot": path, "source": "ISPRA — IdroGEO, indicatori di rischio per Regione e Italia", "url": "https://idrogeo.isprambiente.it/",
        "part": default, "parts": {"tuscany": [t[k]["residentsPct"] for k in order], "italy": [i[k]["residentsPct"] for k in order]},
        "areaParts": {"tuscany": [t[k]["areaPct"] for k in order], "italy": [i[k]["areaPct"] for k in order]},
        "note": (f"Confronto riferito ai residenti esposti nello scenario {default} (residenti Istat {ref}), stessi campi IdroGEO "
                 "delle righe comunali; le quote territoriali per scenario sono in «areaParts»."),
    }
