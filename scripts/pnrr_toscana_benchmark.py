#!/usr/bin/env python3
"""Fotografia PNRR Regione Toscana: snapshot dei sette Comuni e confronto Toscana dallo stesso CSV.

Decisione di Ema (29/11/2026): PNRR aggiornato alla fotografia del 19 novembre 2026, con confronto Toscana;
Italia non disponibile (il feed è regionale). Stessa regola dei valori comunali (`pnrr_toscana_audit`):
area PNRR o PNRR-PNC, PNC puro escluso, Comune soggetto attuatore riconosciuto dal nome, deduplicazione su
id_progetto, importo = importo_finanziato_pnrr, concluso = fase_avanzamento_da_regis «5. conclusione».

Comuni toscani: codici Istat delle localizzazioni del CSV (province 045–053 e 100) con il nome più frequente
per codice; devono essere esattamente 273. Un Comune senza progetti come soggetto attuatore vale zero (il
feed è l'intero portafoglio regionale, non un campione). Residenti Toscana al 1° gennaio dall'Istat POSAS
congelato in `istat-posas-eta-serie.json`.

Uso (fuori dalla CI: il server regionale risponde anche dal container):
  python scripts/pnrr_toscana_benchmark.py --source getOpenData_v6.csv
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

import pnrr_toscana_audit as audit

ROOT = Path(__file__).resolve().parents[1]
TUSCAN_PROVINCES = ("045", "046", "047", "048", "049", "050", "051", "052", "053", "100")
TUSCAN_MUNICIPALITIES = 273
POPULATION_SNAPSHOT = "data/source-snapshots/istat-posas-eta-serie.json"
RECORD_FIELDS = (
    "id_progetto", "cup", "area", "forma_giuridica_soggetto_attuatore", "soggetto_attuatore", "codistat",
    "denominazione_comune_istat", "importo_finanziato_pnrr", "fase_avanzamento_da_regis",
    "fase_avanzamento_da_monitoraggio_progetti", "fase_regis", "data_fine_effettiva_chiusura_intervento",
    "data_elaborazione", "natura",
)


class PnrrBenchmarkError(RuntimeError):
    pass


def tuscan_names(records: Iterable[dict[str, Any]]) -> dict[str, str]:
    """Codice Istat → nome più frequente nelle localizzazioni toscane del CSV."""
    seen: dict[str, Counter] = defaultdict(Counter)
    for row in records:
        code = str(row.get("codistat") or "").strip()
        name = str(row.get("denominazione_comune_istat") or "").strip()
        if len(code) == 6 and code[:3] in TUSCAN_PROVINCES and name:
            seen[code][name] += 1
    names = {}
    for code, counter in seen.items():
        (first, n1), *rest = counter.most_common(2) + [(None, 0)]
        if rest and rest[0][1] == n1:
            raise PnrrBenchmarkError(f"nome non univoco per il codice {code}: {counter}")
        names[code] = first
    if len(names) != TUSCAN_MUNICIPALITIES:
        raise PnrrBenchmarkError(f"Comuni toscani nel CSV: {len(names)}, attesi {TUSCAN_MUNICIPALITIES}")
    normalized = Counter(audit.norm(name) for name in names.values())
    duplicates = [name for name, n in normalized.items() if n > 1]
    if duplicates:
        raise PnrrBenchmarkError(f"nomi toscani duplicati: {duplicates}")
    return names


def select(records: list[dict[str, Any]], names: dict[str, str]) -> tuple[dict[str, dict[str, dict[str, Any]]], set[str]]:
    by_norm = {audit.norm(name): code for code, name in names.items()}
    projects: dict[str, dict[str, dict[str, Any]]] = {code: {} for code in names}
    dates: set[str] = set()
    for row in records:
        if not audit.is_pnrr(row):
            continue
        subject = str(row.get("soggetto_attuatore") or "")
        matches = {code for key, code in by_norm.items() if audit.town_subject_match(subject, key)}
        if len(matches) > 1:
            raise PnrrBenchmarkError(f"soggetto attuatore riconducibile a più Comuni: {subject}")
        if not matches:
            continue
        identity = str(row.get("id_progetto") or row.get("cup") or "").strip()
        if not identity:
            continue
        code = matches.pop()
        for other, chosen in projects.items():
            if other != code and identity in chosen:
                raise PnrrBenchmarkError(f"progetto attribuito a due Comuni: {identity}")
        projects[code][identity] = row
        if row.get("data_elaborazione"):
            dates.add(str(row["data_elaborazione"]).strip())
    return projects, dates


def totals(chosen: dict[str, dict[str, Any]]) -> dict[str, Any]:
    funding = Decimal(0)
    missing = 0
    for row in chosen.values():
        amount = audit.parse_number(row.get("importo_finanziato_pnrr"))
        if amount is None:
            missing += 1
            continue
        funding += Decimal(str(row["importo_finanziato_pnrr"]).strip())
    concluded = sum(audit.concluded_from(row, audit.CANONICAL_CONCLUSION_FIELD) for row in chosen.values())
    return {"projects": len(chosen), "concluded": concluded, "funding": funding, "missingFunding": missing}


def normalized_record(row: dict[str, Any]) -> dict[str, str]:
    out = {}
    for field in RECORD_FIELDS:
        value = str(row.get(field) or "").strip()
        out[field] = "" if audit.norm(value) == "NULL" else value
    return out


def build(source: Path, versilia: dict[str, dict[str, Any]], population: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """`versilia`: codice → {town, population} dal catalogo. Restituisce (snapshot comunale, confronto)."""
    raw = source.read_bytes()
    with source.open("r", encoding="utf-8-sig", errors="replace", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = sorted(audit.REQUIRED_FIELDS - set(reader.fieldnames or []))
        if missing:
            raise PnrrBenchmarkError(f"tracciato incompleto: {missing}")
        records = list(reader)
    names = tuscan_names(records)
    for code, item in versilia.items():
        if audit.norm(names.get(code)) != audit.norm(item["town"]):
            raise PnrrBenchmarkError(f"Comune della Versilia non riconosciuto: {code}")
    projects, dates = select(records, names)
    if len(dates) != 1:
        raise PnrrBenchmarkError(f"date di elaborazione multiple: {sorted(dates)}")
    date = dates.pop()
    sha = hashlib.sha256(raw).hexdigest()

    # Snapshot comunale: stesso formato della fotografia del 25 settembre (record normalizzati dei 7 Comuni).
    selected = []
    per_town = {}
    for code in sorted(versilia, key=lambda c: versilia[c]["town"]):
        chosen = projects[code]
        t = totals(chosen)
        if t["missingFunding"]:
            raise PnrrBenchmarkError(f"importi PNRR mancanti per {code}")
        selected.extend(normalized_record(chosen[k]) for k in chosen)
        per_town[code] = {
            "town": versilia[code]["town"], "selectedProjects": t["projects"], "concludedProjects": t["concluded"],
            "fundingTotal": float(t["funding"]), "population": versilia[code]["population"],
            "fundingPerResident": float(t["funding"]) / versilia[code]["population"],
            "concludedPercent": t["concluded"] / t["projects"] * 100.0,
        }
    snapshot = {
        "schemaVersion": 1, "url": audit.MAIN_CSV_URL, "dataset": audit.DATASET_URL, "dataElaborationDate": date,
        "sourceSnapshotSha256": sha, "sourceBytes": len(raw), "recordsScanned": len(records), "records": selected,
        "perTown": per_town,
        "rule": "Area PNRR o PNRR-PNC (PNC puro escluso); Comune soggetto attuatore; id_progetto univoco; "
                "importo_finanziato_pnrr; concluso = fase_avanzamento_da_regis «5. conclusione».",
    }

    # Confronto Toscana: tutti i 273 Comuni come soggetti attuatori, residenti Istat al 1° gennaio.
    year = date[:4]
    residents = population["residents"]["tuscany"][year]
    tuscany = [totals(projects[code]) for code in names]
    funding = sum((t["funding"] for t in tuscany), Decimal(0))
    count = sum(t["projects"] for t in tuscany)
    concluded = sum(t["concluded"] for t in tuscany)
    with_projects = sum(1 for t in tuscany if t["projects"])
    missing_funding = sum(t["missingFunding"] for t in tuscany)
    v_funding = sum(per_town[c]["fundingTotal"] for c in per_town)
    v_projects = sum(per_town[c]["selectedProjects"] for c in per_town)
    v_concluded = sum(per_town[c]["concludedProjects"] for c in per_town)
    v_residents = sum(per_town[c]["population"] for c in per_town)
    benchmark = {
        "schemaVersion": 1, "year": year, "dataElaborationDate": date, "url": audit.MAIN_CSV_URL,
        "dataset": audit.DATASET_URL, "sourceSnapshotSha256": sha, "recordsScanned": len(records),
        "populationSnapshot": POPULATION_SNAPSHOT, "populationReference": f"{year}-01-01",
        "rule": snapshot["rule"] + " Comuni toscani: codici Istat delle localizzazioni del CSV (nome più frequente).",
        "tuscany": {
            "municipalities": len(names), "municipalitiesWithProjects": with_projects,
            "municipalitiesWithoutProjects": sorted(names[c] for c in names if not projects[c]),
            "projects": count, "concluded": concluded, "funding": float(funding),
            "projectsWithoutFunding": missing_funding, "residents": residents,
            "fundingPerResident": float(funding) / residents, "concludedPercent": concluded / count * 100.0,
        },
        "italy": None,
        "italyReason": "Il feed Regione Toscana copre solo i progetti in Toscana: nessuna base nazionale con la stessa regola.",
        "versilia": {"projects": v_projects, "concluded": v_concluded, "funding": v_funding, "residents": v_residents,
                     "fundingPerResident": v_funding / v_residents, "concludedPercent": v_concluded / v_projects * 100.0},
    }
    gate = []
    if with_projects < TUSCAN_MUNICIPALITIES * 0.9:
        gate.append("meno del 90% dei Comuni toscani con progetti")
    if missing_funding:
        gate.append(f"{missing_funding} progetti senza importo PNRR")
    benchmark["qualityGate"] = {
        "status": "FAIL" if gate else "PASS",
        "note": "; ".join(gate) or (
            f"{len(names)}/{TUSCAN_MUNICIPALITIES} Comuni toscani identificati nel feed, {with_projects} con progetti; "
            "sette Comuni ricalcolati con la stessa regola dei valori pubblicati."),
    }
    return snapshot, benchmark


# Confronto in build (`materialize_closure_benchmarks.py`): solo Toscana, Italia non disponibile.
METRICS = ("pnrrFunding", "pnrrConcluded")
BENCHMARK = "data/source-snapshots/pnrr-toscana-benchmark-2026-11-19.json"


def _it(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def apply_benchmark(key: str, metric: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    if snapshot["year"] != str(metric["meta"]["year"]):
        raise PnrrBenchmarkError("confronto di un altro anno")
    deep_label = metric["method"]["caveat"]
    date = snapshot["dataElaborationDate"]
    months = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
              "ottobre", "novembre", "dicembre")
    if f"Fotografia Regione Toscana {int(date[8:])} {months[int(date[5:7]) - 1]} {date[:4]}." not in deep_label:
        raise PnrrBenchmarkError("confronto di una fotografia diversa da quella pubblicata")
    t = snapshot["tuscany"]
    common = (f"Stesso CSV Regione Toscana ({date[8:]}/{date[5:7]}/{date[:4]}) e stessa regola dei Comuni: tutti i "
              f"{t['municipalities']} Comuni toscani come soggetti attuatori ({t['municipalitiesWithProjects']} con progetti). ")
    if key == "pnrrFunding":
        value = t["fundingPerResident"]
        note = common + (f"{_it(t['funding'])} € di quota PNRR / {_it(t['residents'])} residenti al 1° gennaio {snapshot['year']}. "
                         "Italia non disponibile: il feed copre solo la Toscana.")
    else:
        value = t["concludedPercent"]
        note = common + (f"{_it(t['concluded'])} progetti su {_it(t['projects'])} nella macrofase ReGiS 5. conclusione. "
                         "Italia non disponibile: il feed copre solo la Toscana.")
    metric["meta"]["benchmark"] = {
        "year": snapshot["year"], "tuscany": value, "italy": None,
        "source": "Regione Toscana — Open Data PNRR (stesso file dei Comuni)" + ("; Istat POSAS" if key == "pnrrFunding" else ""),
        "url": snapshot["dataset"], "sourceSnapshot": path, "note": note,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--site-data", type=Path, default=ROOT / "data/site-data.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data/source-snapshots")
    args = parser.parse_args()
    data = json.loads(args.site_data.read_text(encoding="utf-8"))
    pop = {r["code"]: r["value"] for r in data["metrics"]["population"]["rows"]}
    versilia = {t["code"]: {"town": t["name"], "population": pop[t["code"]]} for t in data["towns"]}
    population = json.loads((ROOT / POPULATION_SNAPSHOT).read_text(encoding="utf-8"))
    snapshot, benchmark = build(args.source, versilia, population)
    date = snapshot["dataElaborationDate"]
    for name, value in ((f"pnrr-toscana-{date}.json", snapshot), (f"pnrr-toscana-benchmark-{date}.json", benchmark)):
        (args.output_dir / name).write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(name)
    print(json.dumps({k: v for k, v in benchmark["tuscany"].items() if k != "municipalitiesWithoutProjects"}, ensure_ascii=False))
    print(json.dumps(benchmark["versilia"], ensure_ascii=False))


if __name__ == "__main__":
    main()
