#!/usr/bin/env python3
"""Regression matrix for the single final publishability decision."""
from __future__ import annotations

import copy
from datetime import date

import opportunity_daily_refresh as daily
import opportunity_regione_toscana_guard as regional


def _base() -> dict:
    return {
        "opportunities": [{"id": "verified"}],
        "continuityHold": [],
        "coverageHold": [],
        "backtest": {"passed": True},
        "coverageAudit": {
            "status": "pass",
            "runtimeUncoveredFamilies": [],
        },
        "regionalCompleteness": {"status": "pass"},
    }


def test_clean_run() -> None:
    assert daily._publishability_problems(_base()) == []


def test_simultaneous_continuity_coverage_and_regional_failure() -> None:
    result = _base()
    result["continuityHold"] = [{"identity_key": "rule:missing"}]
    result["coverageHold"] = [{"coverage_id": "missing-coverage"}]
    result["regionalCompleteness"] = {"status": "fail"}
    assert daily._publishability_problems(result) == [
        "continuityHold=1",
        "coverageHold=1",
        "regionalCompleteness=fail",
    ]


def test_backtest_and_runtime_coverage_are_not_hidden() -> None:
    result = _base()
    result["backtest"] = {"passed": False}
    result["coverageAudit"] = {
        "status": "fail",
        "runtimeUncoveredFamilies": ["maritime-coastal"],
    }
    assert daily._publishability_problems(result) == [
        "backtest=fail",
        "coverageAudit=fail",
    ]


def test_empty_output_is_an_independent_blocker() -> None:
    result = _base()
    result["opportunities"] = []
    assert daily._publishability_problems(result) == ["opportunities=0"]


def test_recent_date_replay_reconciles_before_final_decision() -> None:
    """Replay 09/09, 10/09 and 11/09 instead of one hard-coded green day."""
    canonical = {
        "title": "Avviso Mercati Rionali",
        "url": "https://www.sviluppo.toscana.it/bando/avviso-mercati-rionali/",
        "deadline_at": "2026-09-15",
        "rule_id": "st-mercati-rionali-2026",
        "verified_direct": True,
    }
    for run_day in (date(2026, 9, 9), date(2026, 9, 10), date(2026, 9, 11)):
        published = date(2026, 9, 2)
        candidate = {
            "title": "Mercati rionali: contributi ai Comuni",
            "url": "https://www.regione.toscana.it/it/-/mercati-rionali-contributi-ai-comuni-per-ammodernamento-ampliamento-e-riqualificazione",
            "summary": "Comuni della Regione Toscana",
            "published_at": published.isoformat(),
            "age_days": (run_day - published).days,
            "deadline_at": "2026-09-15",
        }
        result = _base()
        result["opportunities"] = [copy.deepcopy(canonical)]
        result["reviewQueue"] = [copy.deepcopy(candidate)]
        result["discoveryQueue"] = []
        result["counts"] = {}
        regional.apply(result, run_day, candidates=[copy.deepcopy(candidate)])
        assert result["regionalCompleteness"]["status"] == "pass", (run_day, result)
        assert result["coverageHold"] == [], (run_day, result)
        assert daily._publishability_problems(result) == [], (run_day, result)



def test_scan_budget_exhaustion_blocks_publication() -> None:
    from types import SimpleNamespace
    import opportunity_daily_refresh_resilient as resilient

    previous_budget = resilient.discovery.LIVE_BUDGET
    previous_runtime = resilient._runtime_uncovered_families
    previous_assert = resilient._ORIGINAL_ASSERT
    try:
        resilient.discovery.LIVE_BUDGET = SimpleNamespace(scan_exhausted=True)
        resilient._runtime_uncovered_families = lambda result: []
        resilient._ORIGINAL_ASSERT = daily._assert_publishable
        result = _base()
        try:
            resilient._assert_publishable_hardened(result)
        except RuntimeError as exc:
            assert "coverageAudit=fail" in str(exc)
        else:
            raise AssertionError("Incomplete scan must not publish even with recent source health")
        assert result["coverageAudit"]["transportBudget"]["status"] == "fail"
    finally:
        resilient.discovery.LIVE_BUDGET = previous_budget
        resilient._runtime_uncovered_families = previous_runtime
        resilient._ORIGINAL_ASSERT = previous_assert



def test_verified_policy_keeps_gaps_visible_and_content_gates_blocking() -> None:
    import os
    from unittest.mock import patch
    import opportunity_daily_refresh_resilient as resilient
    import opportunity_daily_refresh_stable as stable
    from opportunity_runtime_snapshot import discovery_coverage_errors, validation_errors
    from build_opportunity_preview_v04 import _overview
    uncovered = ["education-school-infrastructure"]
    base = _base()
    base["transportAudit"] = {"sources": [{"sourceId": "mim-enti-locali", "runtimeStatus": "error", "consecutiveFailures": 8}]}
    with patch.dict(os.environ, {"OPPORTUNITY_DISCOVERY_POLICY": "verified-opportunities-v1"}), \
         patch.object(resilient, "_runtime_uncovered_families", return_value=uncovered), \
         patch.object(resilient, "_ORIGINAL_ASSERT", daily._assert_publishable), \
         patch.object(resilient.discovery, "LIVE_BUDGET", None), \
         patch.object(stable, "_write_publishability_diagnostic") as diagnostic:
        result = copy.deepcopy(base)
        resilient._assert_publishable_hardened(result)
        assert result["coverageAudit"]["runtimeUncoveredFamilies"] == uncovered
        assert result["discoveryCoverage"]["status"] == "degraded"
        assert result["transportAudit"]["sources"][0]["consecutiveFailures"] == 8
        assert discovery_coverage_errors(result) == []
        diagnostic.assert_called_once()
        assert "Ricerca degradata" in _overview(result)
        assert "Istruzione, edilizia e servizi scolastici" in _overview(result)
        for key, value in (("continuityHold", [{}]), ("coverageHold", [{}]), ("backtest", {"passed": False}), ("coverageAudit", {"status": "fail"}), ("regionalCompleteness", {"status": "fail"}), ("opportunities", [])):
            blocked = copy.deepcopy(base)
            blocked[key] = value
            with patch.object(daily, "_write_continuity_diagnostic"):
                try:
                    resilient._assert_publishable_hardened(blocked)
                except RuntimeError:
                    pass
                else:
                    raise AssertionError("Verified-only policy bypassed " + key)
        from types import SimpleNamespace
        with patch.object(resilient.discovery, "LIVE_BUDGET", SimpleNamespace(scan_exhausted=True)):
            try:
                resilient._assert_publishable_hardened(copy.deepcopy(base))
            except RuntimeError:
                pass
            else:
                raise AssertionError("Verified-only policy bypassed scan budget")
    clean = {**result, "releaseVersion": "0.4.4", "dailyHardeningVersion": "0.4.4-h5", "referenceDate": "2026-10-09"}
    assert validation_errors(clean, date(2026, 10, 9)) == []
    from materialize_opportunity_release_snapshot import _daily_is_publishable
    assert _daily_is_publishable(clean, {"referenceDate": "2026-08-24"})
    for mutation in ({"discoveryCoverage": {}}, {"discoveryCoverage": {"policy": "fake", "status": "degraded", "uncoveredFamilies": uncovered}}, {"transportAudit": {}}):
        assert validation_errors({**clean, **mutation}, date(2026, 10, 9))
        assert not _daily_is_publishable({**clean, **mutation}, {"referenceDate": "2026-08-24"})
    with patch.dict(os.environ, {"OPPORTUNITY_DISCOVERY_POLICY": "strict"}), \
         patch.object(resilient, "_runtime_uncovered_families", return_value=uncovered), \
         patch.object(resilient, "_ORIGINAL_ASSERT", daily._assert_publishable), \
         patch.object(resilient.discovery, "LIVE_BUDGET", None):
        try:
            resilient._assert_publishable_hardened(copy.deepcopy(base))
        except RuntimeError:
            pass
        else:
            raise AssertionError("Strict policy stopped blocking discovery gaps")

def test_december_municipal_cards_use_reviewed_details() -> None:
    from opportunity_daily_refresh_audit_fixed import _inject_fix_entries, _load_fixes
    from opportunity_municipal_relevance import apply_to_payload

    bio_id = "auto-9b0d97585d3b107d"
    dimore_id = "mlps-dimore-2026"
    old_id = "auto-14e1274467d3fa06"
    entries = {x["coverage_id"]: x for x in _load_fixes()["verifiedEntries"]}
    bio, dimore = entries[bio_id], entries[dimore_id]
    old = next(x for x in _load_fixes()["publicationExclusions"] if x["coverage_id"] == old_id)
    hold = {"coverage_id": "unrelated-hold", "reason": "unresolved"}
    result = {
        "opportunities": [
            {"coverage_id": "unclassified-bio", "url": bio["url"],
             "municipality_role": "partner", "partnership_required": True, "auto_qualification": {}},
            {"coverage_id": old_id, "url": old["url"], "deadline_at": "2027-01-15"},
        ],
        "continuityHold": [{"coverage_id": old_id, "url": old["url"]}],
        "coverageHold": [hold],
    }
    details = {entry["url"]: "<p>" + " ".join(entry["required_terms"]) + "</p>"
               for entry in (bio, dimore)}
    for _ in range(2):
        _inject_fix_entries(result, date(2026, 12, 4), detail_payloads=details, live=False)
    cards = {row["coverage_id"]: row for row in result["opportunities"]}
    assert sum(row["url"] == bio["url"] for row in result["opportunities"]) == 1
    assert sum(row["url"] == dimore["url"] for row in result["opportunities"]) == 1
    assert old_id not in cards and result["continuityHold"] == []
    assert hold in result["coverageHold"]
    apply_to_payload(result)
    assert cards[bio_id]["municipality_role"] == "direct_applicant"
    assert cards[bio_id]["municipal_headline"]
    assert not cards[bio_id]["partnership_required"] and "auto_qualification" not in cards[bio_id]
    assert (cards[bio_id]["deadline_at"], cards[bio_id]["deadline_time"]) == ("2027-03-03", "14:00")
    assert cards[dimore_id]["url"] == dimore["url"]
    assert (cards[dimore_id]["deadline_at"], cards[dimore_id]["deadline_time"]) == ("2027-03-05", "23:59")


def test_december_road_fund_and_design_fund_cleanup() -> None:
    from opportunity_daily_refresh_audit_fixed import _inject_fix_entries, _load_fixes
    from opportunity_municipal_relevance import apply_to_payload
    from run_opportunity_radar_v04 import _active_current_sentinel, _load, VERIFIED_V04

    design_id = "auto-571b3ac4bf027071"
    road_ids = {"auto-5d94682f2f8d1853", "mit-fondo-piccoli-comuni-2026"}
    design = next(x for x in _load_fixes()["verifiedEntries"] if x["coverage_id"] == design_id)
    archived = {"id": "auto-0793e7af19460540", "deadline_at": "2026-11-30",
                "url": "https://ancitoscana.it/fondo-investimenti-stradale-nei-piccoli-comuni-2026/"}
    seeds = {row["coverage_id"]: row for row in _load(VERIFIED_V04)["entries"]}
    case = {"expected": "current", "coverage_id": "mit-fondo-piccoli-comuni-2026"}
    assert _active_current_sentinel(case, date(2026, 8, 22), seeds)
    assert not _active_current_sentinel(case, date(2026, 12, 5), seeds)

    rows = [{"coverage_id": x["coverage_id"], "url": x["url"]}
            for x in _load_fixes()["publicationExclusions"] if x["coverage_id"] in road_ids]
    assert len(rows) == 2
    result = {"opportunities": [
        *rows,
        {"coverage_id": design_id, "title": "Comunicato del 27 novembre 2026",
         "url": "https://dait.interno.gov.it/finanza-locale/notizie/comunicato-del-27-novembre-2026"},
    ], "continuityHold": list(rows), "archive": [archived]}
    details = {x["url"]: "<p>" + " ".join(x["required_terms"]) + "</p>"
               for x in _load_fixes()["verifiedEntries"]}
    for _ in range(2):
        _inject_fix_entries(result, date(2026, 12, 5), detail_payloads=details, live=False)
    apply_to_payload(result)
    assert not road_ids.intersection(x["coverage_id"] for x in result["opportunities"])
    assert result["continuityHold"] == []
    assert archived in result["archive"]
    design_cards = [x for x in result["opportunities"] if x["coverage_id"] == design_id]
    assert len(design_cards) == 1
    card = design_cards[0]
    assert card["title"] == "Fondo spese di progettazione 2027 — enti locali"
    assert (card["deadline_at"], card["deadline_time"]) == ("2027-01-15", "23:59")
    assert "2025–2026" in card["project_requirements"] and "GLF-MOP" in card["project_requirements"]
    assert card["municipal_headline"]
    assert len(card["municipalities"]) == 7


def main() -> int:
    test_december_road_fund_and_design_fund_cleanup()
    test_december_municipal_cards_use_reviewed_details()
    test_verified_policy_keeps_gaps_visible_and_content_gates_blocking()
    test_scan_budget_exhaustion_blocks_publication()
    test_clean_run()
    test_simultaneous_continuity_coverage_and_regional_failure()
    test_backtest_and_runtime_coverage_are_not_hidden()
    test_empty_output_is_an_independent_blocker()
    test_recent_date_replay_reconciles_before_final_decision()
    print("Publishability finale Radar: 6 scenari + replay 09/09-11/09 PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
