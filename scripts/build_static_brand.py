#!/usr/bin/env python3
"""Transactional entry point for the production static build."""
from __future__ import annotations

import runpy
from pathlib import Path

from build_static_brand_impl import *  # noqa: F401,F403
from ephemeral_build_workspace import public_build_workspace

ROOT = Path(__file__).resolve().parents[1]
IMPLEMENTATION = ROOT / "scripts" / "build_static_brand_impl.py"
OPPORTUNITY_MATERIALIZER = ROOT / "scripts" / "materialize_opportunity_release_snapshot.py"
FRAGILITA_MATERIALIZER = (ROOT / "scripts" / "materialize_fragilita_release.py").resolve()
FRAGILITA_RUNTIME_PATCH = (ROOT / "scripts" / "patch_fragilita_runtime.py").resolve()
ECONOMIA_PRODOTTA_MATERIALIZER = ROOT / "scripts" / "materialize_economia_prodotta_release.py"
BIOMETRIA_MATERIALIZER = ROOT / "scripts" / "materialize_biometria_comune_release.py"
TERRITORIO_UCS_MATERIALIZER = ROOT / "scripts" / "materialize_territorio_ucs_release.py"
FORESTE_COMUNE_MATERIALIZER = ROOT / "scripts" / "materialize_foreste_comune_release.py"
TERRITORIO_UCS_REFINER = ROOT / "scripts" / "refine_territorio_ucs_release_v2.py"
TERRITORIO_V137_MATERIALIZER = ROOT / "scripts" / "materialize_territorio_v137.py"
TERRITORIO_V137_RUNTIME_PATCH = ROOT / "scripts" / "patch_territorio_v137_runtime.py"
INVALSI_V138_PAYLOAD = ROOT / "scripts" / "materialize_invalsi_v138_payload.py"
INVALSI_V138_RUNTIME_RUNNER = ROOT / "scripts" / "run_invalsi_v138_runtime.py"
BILANCI_V139_MATERIALIZER = ROOT / "scripts" / "apply_bilanci_v139.py"
SALUTE_V140_MATERIALIZER = ROOT / "scripts" / "materialize_salute_v140.py"
SALUTE_V140_DEMOGRAPHICS_MATERIALIZER = ROOT / "scripts" / "materialize_salute_demographics_v140.py"
SALUTE_V140_RUNTIME_CORE = ROOT / "scripts" / "patch_salute_v140_runtime_core.py"
SALUTE_V140_DEMOGRAPHICS_RUNTIME_PATCH = ROOT / "scripts" / "patch_salute_v140_demographics_runtime.py"
PER_CAPITA_REFERENCE_MATERIALIZER = ROOT / "scripts" / "apply_per_capita_reference_contract.py"
PER_CAPITA_REFERENCE_RUNTIME_PATCH = ROOT / "scripts" / "patch_per_capita_reference_runtime.py"
BILANCI_V139_TEST = ROOT / "scripts" / "test_bilanci_v139.py"
A3_5_DEMOGRAPHY_SEX_MATERIALIZER = ROOT / "scripts" / "materialize_a3_5_demography_sex.py"
A3_5_OPENBDAP_RATIO_MATERIALIZER = ROOT / "scripts" / "materialize_a3_5_openbdap_ratio_components.py"
A3_5_FRAME_SBS_MATERIALIZER = ROOT / "scripts" / "materialize_a3_5_frame_sbs_dimensions.py"
A3_5_ISTAT_CENSUS_COMPONENTS_MATERIALIZER = ROOT / "scripts" / "materialize_a3_5_istat_census_components.py"
A3_5_SOURCE_BACKED_COMPANIONS_MATERIALIZER = ROOT / "scripts" / "materialize_a3_5_source_backed_companions.py"
A3_5_HISTORICAL_MEF_MATERIALIZER = ROOT / "scripts" / "materialize_a3_5_historical_mef_companions.py"
A3_5_ARS_LEGACY_HISTORY_MATERIALIZER = ROOT / "scripts" / "materialize_a3_5_ars_legacy_history.py"
A3_5_OFFICIAL_COMPANIONS_MATERIALIZER = ROOT / "scripts" / "materialize_a3_5_official_companions.py"
A3_BENCHMARK_FRAME_SBS_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_frame_sbs.py"
A3_BENCHMARK_ISTAT_FAMILIES_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_istat_families.py"
A3_BENCHMARK_MIM_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_mim.py"
A3_BENCHMARK_MIM_BUILDINGS_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_mim_buildings.py"
A3_BENCHMARK_MEF_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_mef.py"
A3_BENCHMARK_DEMOGRAPHY_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_demography.py"
A3_BENCHMARK_CENSUS_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_census.py"
A3_BENCHMARK_CENSUS_2024_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_census_2024.py"
A3_BENCHMARK_GEOGRAPHY_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_geography.py"
A3_BENCHMARK_MEF_RESIDUAL_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_mef_residual.py"
A3_BENCHMARK_TOSCANA_INDICATORS_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_toscana_indicators.py"
A3_BENCHMARK_SIOPE_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_siope.py"
A3_BENCHMARK_FANIN_PASS_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_fanin_pass.py"
A3_BENCHMARK_FRAGILITY_MATERIALIZER = ROOT / "scripts" / "materialize_a3_benchmark_fragility.py"
A3_ENRICHMENT_EVIDENCE_MATERIALIZER = ROOT / "scripts" / "apply_enrichment_evidence_audit15.py"
A3_PUBLICATION_ADAPTER = ROOT / "scripts" / "materialize_a3_publication_adapter.py"
BANK_BRANCHES_MATERIALIZER = ROOT / "scripts" / "materialize_bank_branches.py"
STANDARD_NEEDS_MATERIALIZER = ROOT / "scripts" / "materialize_opencivitas_needs.py"
MUNICIPAL_PROPERTY_MATERIALIZER = ROOT / "scripts" / "materialize_municipal_property.py"
HOUSEHOLD_SIZE_MATERIALIZER = ROOT / "scripts" / "materialize_household_size_history.py"
OPENBDAP_BENCHMARK_MATERIALIZER = ROOT / "scripts" / "materialize_openbdap_benchmarks.py"
VEHICLES_HISTORY_MATERIALIZER = ROOT / "scripts" / "materialize_vehicles_history.py"
TAXPAYERS_HISTORY_MATERIALIZER = ROOT / "scripts" / "materialize_taxpayers_history.py"
SCHOOL_HISTORY_MATERIALIZER = ROOT / "scripts" / "materialize_school_history.py"
MICRO_UNITS_HISTORY_MATERIALIZER = ROOT / "scripts" / "materialize_micro_units_history.py"
TOURISM_INTENSITY_HISTORY_MATERIALIZER = ROOT / "scripts" / "materialize_tourism_intensity_history.py"
SIOPE_CASH_BENCHMARK_MATERIALIZER = ROOT / "scripts" / "materialize_siope_cash_benchmarks.py"
POPULATION_DENSITY_HISTORY_MATERIALIZER = ROOT / "scripts" / "materialize_population_density_history.py"
IRPEF_BENCHMARK_MATERIALIZER = ROOT / "scripts" / "materialize_irpef_benchmarks.py"
PHARMACY_HISTORY_MATERIALIZER = ROOT / "scripts" / "materialize_pharmacy_history.py"
IMU_BENCHMARK_MATERIALIZER = ROOT / "scripts" / "materialize_imu_benchmark.py"
IRPEF_HISTORY_MATERIALIZER = ROOT / "scripts" / "materialize_irpef_history.py"
OMI_HISTORY_MATERIALIZER = ROOT / "scripts" / "materialize_omi_history.py"
TARI_NOTE_MATERIALIZER = ROOT / "scripts" / "materialize_tari_note.py"
ANNUAL_HISTORIES_MATERIALIZER = ROOT / "scripts" / "materialize_annual_histories.py"
CLOSURE_BENCHMARKS_MATERIALIZER = ROOT / "scripts" / "materialize_closure_benchmarks.py"
INCOME_DISTRIBUTION_HISTORY_MATERIALIZER = ROOT / "scripts" / "materialize_income_distribution_history.py"

_ORIGINAL_RUN_PATH = runpy.run_path


def _run_path_with_fragilita_r3_fix(path_name, *args, **kwargs):
    """Execute the v1.33 runtime materializer with the two R3 grouping fixes.

    This keeps the production build transactional: the tracked patch source is not
    rewritten inside the ephemeral workspace, while the generated runtime receives
    exactly the reviewed R3 expressions before prerendering.
    """
    path = Path(path_name).resolve()
    if path == FRAGILITA_MATERIALIZER:
        result = _ORIGINAL_RUN_PATH(path_name, *args, **kwargs)
        _ORIGINAL_RUN_PATH(str(ECONOMIA_PRODOTTA_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(BIOMETRIA_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(TERRITORIO_UCS_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(FORESTE_COMUNE_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(TERRITORIO_UCS_REFINER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(TERRITORIO_V137_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(TERRITORIO_V137_RUNTIME_PATCH), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(INVALSI_V138_PAYLOAD), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(INVALSI_V138_RUNTIME_RUNNER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(BILANCI_V139_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(PER_CAPITA_REFERENCE_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(PER_CAPITA_REFERENCE_RUNTIME_PATCH), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(BILANCI_V139_TEST), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(SALUTE_V140_MATERIALIZER), run_name="__main__")
        demographic_ns = _ORIGINAL_RUN_PATH(str(SALUTE_V140_DEMOGRAPHICS_MATERIALIZER))
        demographic_ns["main"]()
        _ORIGINAL_RUN_PATH(str(SALUTE_V140_RUNTIME_CORE), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(SALUTE_V140_DEMOGRAPHICS_RUNTIME_PATCH), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_5_DEMOGRAPHY_SEX_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_5_OPENBDAP_RATIO_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_5_FRAME_SBS_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_5_ISTAT_CENSUS_COMPONENTS_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_5_SOURCE_BACKED_COMPANIONS_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_5_HISTORICAL_MEF_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_5_ARS_LEGACY_HISTORY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_5_OFFICIAL_COMPANIONS_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_FRAME_SBS_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_ISTAT_FAMILIES_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_MIM_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_MIM_BUILDINGS_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_MEF_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_DEMOGRAPHY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_CENSUS_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_CENSUS_2024_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_GEOGRAPHY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_MEF_RESIDUAL_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_TOSCANA_INDICATORS_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_SIOPE_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_FANIN_PASS_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_BENCHMARK_FRAGILITY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_ENRICHMENT_EVIDENCE_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(A3_PUBLICATION_ADAPTER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(BANK_BRANCHES_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(STANDARD_NEEDS_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(MUNICIPAL_PROPERTY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(HOUSEHOLD_SIZE_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(OPENBDAP_BENCHMARK_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(VEHICLES_HISTORY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(TAXPAYERS_HISTORY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(SCHOOL_HISTORY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(MICRO_UNITS_HISTORY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(TOURISM_INTENSITY_HISTORY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(SIOPE_CASH_BENCHMARK_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(POPULATION_DENSITY_HISTORY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(IRPEF_BENCHMARK_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(PHARMACY_HISTORY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(IMU_BENCHMARK_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(IRPEF_HISTORY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(OMI_HISTORY_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(TARI_NOTE_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(ANNUAL_HISTORIES_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(CLOSURE_BENCHMARKS_MATERIALIZER), run_name="__main__")
        _ORIGINAL_RUN_PATH(str(INCOME_DISTRIBUTION_HISTORY_MATERIALIZER), run_name="__main__")
        return result
    if path != FRAGILITA_RUNTIME_PATCH:
        return _ORIGINAL_RUN_PATH(path_name, *args, **kwargs)

    source = path.read_text(encoding="utf-8")
    fixes = (
        (
            'b=replace_once(b,"(omi || stock || securityMeasures) ? options[0] : null)"',
            'b=replace_once(b,"((omi || stock || securityMeasures) ? options[0] : null)"',
        ),
        (
            '","securityMeasures ? compositeSelectionAggregate(metric,\'part-0\') : (hydroRisk ? compositeSelectionAggregate(metric,metric.meta.defaultScenario) : null)",\'town aggregate summary\')',
            '","(securityMeasures ? compositeSelectionAggregate(metric,\'part-0\') : (hydroRisk ? compositeSelectionAggregate(metric,metric.meta.defaultScenario) : null))",\'town aggregate summary\')',
        ),
    )
    for old, new in fixes:
        if source.count(old) != 1:
            raise RuntimeError(f"Fix R3 fragilità non applicabile in modo univoco: {old}")
        source = source.replace(old, new, 1)

    globals_dict = {
        "__name__": kwargs.get("run_name") or "<run_path>",
        "__file__": str(path),
        "__cached__": None,
        "__doc__": None,
        "__loader__": None,
        "__package__": "",
        "__spec__": None,
    }
    exec(compile(source, str(path), "exec"), globals_dict)
    return globals_dict


if __name__ == "__main__":
    with public_build_workspace():
        _ORIGINAL_RUN_PATH(str(OPPORTUNITY_MATERIALIZER), run_name="__main__")
        runpy.run_path = _run_path_with_fragilita_r3_fix
        try:
            _ORIGINAL_RUN_PATH(str(IMPLEMENTATION), run_name="__main__")
        finally:
            runpy.run_path = _ORIGINAL_RUN_PATH
    # Provenance must read the restored canonical snapshots, never temporary
    # materialization overlays. Only derived dist/ is written by the A7 step.
    from build_a7_public_page import build as build_a7_public_page
    build_a7_public_page(DIST)
    from materialize_a7_public_explorer import materialize as materialize_a7_public_explorer
    materialize_a7_public_explorer(DIST)
    from build_dossier_reports import build as build_dossier_reports
    build_dossier_reports(DIST)
