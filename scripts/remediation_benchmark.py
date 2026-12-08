#!/usr/bin/env python3
"""Confronto Toscana dei procedimenti di bonifica SISBON ogni 10.000 residenti (lotto 11, decisione di Ema).

Lo snapshot pubblico SISBON già nel repository (`sisbon-public-<data>.csv.gz.b64`) è l'intero elenco regionale.
Stessa regola dei Comuni (`update_sisbon_public.procedures`): un procedimento per codice regionale, attivo o chiuso
secondo il codice dello stato. Nell'elenco regionale ci sono quattro stati che nei sette Comuni non compaiono:
20 (siti nella perimetrazione degli ex SIN), 30 (notifica ex DM 471/99) e 90 (progetto di bonifica approvato) sono
procedimenti aperti e contano tra gli attivi; 250 (bonifica conclusa) e 260 (MISP conclusa), comparsi
nell'elenco dell'8/12/2026, sono iter conclusi e contano tra i chiusi; 300 (procedimento sostituito da altri) non conta, perché i
procedimenti che lo sostituiscono sono già nell'elenco. Residenti Istat POSAS al 1° gennaio dell'anno dello
snapshot SISBON (Toscana dallo snapshot POSAS, Versilia dall'indicatore della popolazione).

`python3 scripts/remediation_benchmark.py` scrive `data/source-snapshots/sisbon-toscana-benchmark-<data>.json`
dopo aver ricalcolato i sette Comuni; in build `apply_benchmark` aggiunge `meta.benchmark` con iter attivi e chiusi
ogni 10.000 residenti.
"""
from __future__ import annotations

import base64
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
from typing import Any

import update_sisbon_public as sisbon

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-12-08"  # prima 2026-10-11
RAW = f"data/source-snapshots/sisbon-public-{DATE}.csv.gz.b64"
POPULATION = "data/source-snapshots/istat-posas-eta-serie.json"
BENCHMARK = f"data/source-snapshots/sisbon-toscana-benchmark-{DATE}.json"
METRIC = "remediationProceedings"
METRICS = (METRIC,)
EXTRA_ACTIVE = {"20", "30", "90"}
# Comparsi nell'elenco dell'8/12/2026, un procedimento ciascuno, fuori dai sette Comuni: 250 «Bonifica conclusa
# (certificazione avvenuta bonifica)» e 260 «MISP conclusa (certificazione MISP)» sono iter conclusi, quindi chiusi.
EXTRA_CLOSED = {"250", "260"}
SUPERSEDED = {"300"}
PER = 10_000
LABELS = {"active": "Iter attivi ogni 10.000 residenti", "closed": "Iter chiusi ogni 10.000 residenti"}


MONTHS = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
          "novembre", "dicembre")


def italian_date(iso: str) -> str:
    y, m, d = (int(x) for x in iso.split("-"))
    return f"{d} {MONTHS[m - 1]} {y}"


class RemediationError(RuntimeError):
    pass


def raw_csv() -> bytes:
    return gzip.decompress(base64.b64decode((ROOT / RAW).read_bytes()))


def regional(raw: bytes) -> dict[str, int]:
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    ids = [r["codice_regionale"].strip() for r in rows]
    if not all(ids) or len(set(ids)) != len(ids):
        raise RemediationError("SISBON: codici regionali mancanti o duplicati")
    out = {"active": 0, "closed": 0, "superseded": 0, "records": len(rows)}
    for r in rows:
        state = r["d_stato_proc"].split("-", 1)[0]
        if state in sisbon.CLOSED | EXTRA_CLOSED:
            out["closed"] += 1
        elif state in sisbon.ACTIVE | EXTRA_ACTIVE:
            out["active"] += 1
        elif state in SUPERSEDED:
            out["superseded"] += 1
        else:
            raise RemediationError(f"SISBON: stato non classificato {state}")
    return out


def build(raw: bytes, residents_tuscany: int, towns: list[dict[str, Any]], published: dict[str, dict[str, int]]) -> dict[str, Any]:
    """`towns`: [{code, name, population}]; `published`: codice → {active, closed} pubblicati."""
    rows = sisbon.procedures(raw, [{"code": t["code"], "name": t["name"]} for t in towns])
    local = {t["code"]: {"active": 0, "closed": 0} for t in towns}
    for r in rows:
        local[r["townCode"]][r["status"]] += 1
    if local != published:
        raise RemediationError(f"SISBON: i sette Comuni ricalcolati non coincidono con i pubblicati: {local}")
    tus = regional(raw)
    v = {k: sum(x[k] for x in local.values()) for k in ("active", "closed")}
    v_res = sum(t["population"] for t in towns)
    return {
        "schemaVersion": 1, "metric": METRIC, "snapshotDate": DATE, "populationReference": f"{DATE[:4]}-01-01",
        "raw": {"path": RAW, "sha256": hashlib.sha256(raw).hexdigest()},
        "rule": "Iter attivi e chiusi per codice regionale univoco ogni 10.000 residenti; stati 20, 30 e 90 tra gli attivi, 250 e 260 tra i chiusi, 300 escluso.",
        "tuscany": {**tus, "residents": residents_tuscany, "per10k": {k: tus[k] / residents_tuscany * PER for k in ("active", "closed")}},
        "versilia": {**v, "residents": v_res, "per10k": {k: v[k] / v_res * PER for k in ("active", "closed")}},
        "qualityGate": {"status": "PASS", "checks": ["sette Comuni ricalcolati uguali ai conteggi pubblicati (attivi e chiusi)",
                                                     "ogni stato regionale classificato; codici regionali univoci"]},
    }


def apply_benchmark(key: str, metric: dict[str, Any], snap: dict[str, Any], path: str) -> None:
    agg = {p["key"]: p["value"] for p in metric["aggregate"]["parts"]}
    if agg != {k: snap["versilia"][k] for k in ("active", "closed")}:
        raise RemediationError("SISBON: aggregato Versilia diverso dallo snapshot del confronto")
    t, v = snap["tuscany"], snap["versilia"]
    entries = {k: {"label": LABELS[k], "unit": "per10k", "tuscany": t["per10k"][k], "versilia": v["per10k"][k],
                   "versiliaNote": f"{v[k]} iter / {v['residents']:,} residenti dei sette Comuni × 10.000".replace(",", ".")} for k in ("active", "closed")}
    metric["meta"]["benchmark"] = {
        "year": italian_date(snap["snapshotDate"]), "tuscany": t["per10k"]["active"], "italy": None, "unit": "per10k",
        "source": "Regione Toscana — SISBON, elenco pubblico regionale; Istat POSAS", "url": sisbon.URL,
        "sourceSnapshot": path, "defaultPart": "active", "byPart": entries,
        "note": (f"Procedimenti per codice regionale ogni 10.000 residenti al 1° gennaio {snap['populationReference'][:4]}, "
                 f"stesso elenco SISBON dei Comuni. Toscana: {t['active']:,} attivi e {t['closed']:,} chiusi su {t['residents']:,} "
                 f"residenti; gli stati 20, 30 e 90 (assenti in Versilia) contano tra gli attivi, i {t['superseded']} procedimenti "
                 "sostituiti da altri non contano. Per l'Italia non esiste un elenco con la stessa regola.").replace(",", "."),
    }


def main() -> None:
    data = json.loads((ROOT / "dist" / "data" / "site-data.json").read_text(encoding="utf-8"))
    metric = data["metrics"][METRIC]
    pop = {r["code"]: r["value"] for r in data["metrics"]["population"]["rows"]}
    if str(data["metrics"]["population"]["meta"]["year"]) != DATE[:4]:
        raise RemediationError("popolazione pubblicata non riferita al 1° gennaio dell'anno dello snapshot")
    towns = [{"code": t["code"], "name": t["name"], "population": pop[t["code"]]} for t in data["towns"]]
    published = {r["code"]: {p["key"]: p["value"] for p in r["parts"]} for r in metric["rows"]}
    residents = json.loads((ROOT / POPULATION).read_text(encoding="utf-8"))["residents"]["tuscany"][DATE[:4]]
    snap = build(raw_csv(), residents, towns, published)
    (ROOT / BENCHMARK).write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("SISBON Toscana:", snap["tuscany"]["per10k"], "Versilia:", snap["versilia"]["per10k"])


if __name__ == "__main__":
    main()
