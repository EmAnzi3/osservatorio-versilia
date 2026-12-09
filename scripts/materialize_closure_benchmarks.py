#!/usr/bin/env python3
"""Aggiunge in build i confronti Toscana/Italia acquisiti nella chiusura dei confronti (un modulo per fonte).

Ogni modulo in `MODULES` espone `SNAPSHOT` (con `{year}`), `METRIC` e `apply(metric, snapshot, path)`; si usa
lo snapshot dell'anno pubblicato dell'indicatore, con qualityGate PASS. Snapshot assente: nessun confronto.
Un modulo con più indicatori espone invece `BENCHMARK` (con `{year}`), `METRICS` e
`apply_benchmark(key, metric, snapshot, path)`.
"""
from __future__ import annotations

import importlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "site-data.json"
MODULES = ("income_distribution_benchmark", "rgs_staff_history", "fuel_benchmark", "school_sites_history", "hospital_history",
           "pnrr_toscana_benchmark", "turnout_benchmark", "social_spending_history",
           "bathing_history", "forest_benchmark", "shoreline_benchmark", "idrogeo_benchmark",
           "climate_reference", "bathing_quality_history", "territory_benchmark", "remediation_benchmark", "agri_census_benchmark",
           "ucs_artificial_classes", "ispra_soil_sensitive")


def main() -> None:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    applied = []
    for name in MODULES:
        module = importlib.import_module(name)
        multi = hasattr(module, "METRICS")
        for key in (module.METRICS if multi else (module.METRIC,)):
            metric = data["metrics"].get(key)
            if metric is None and key in getattr(module, "RELEASE_ONLY", ()):
                continue  # indicatori dell'overlay Agricoltura II: esistono solo nella build di release
            if metric is None:
                raise KeyError(f"{name}: indicatore {key} assente")
            rel = (module.BENCHMARK if multi else module.SNAPSHOT).format(year=metric["meta"]["year"])
            path = ROOT / rel
            if not path.exists():
                continue
            snapshot = json.loads(path.read_text(encoding="utf-8"))
            if snapshot.get("qualityGate", {}).get("status") != "PASS":
                raise RuntimeError(f"{name}: snapshot senza controllo di qualità")
            if multi:
                module.apply_benchmark(key, metric, snapshot, rel)
            else:
                module.apply(metric, snapshot, rel)
            applied.append(key)
    DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Confronti della chiusura: " + (", ".join(applied) or "nessuno"))


if __name__ == "__main__":
    main()
