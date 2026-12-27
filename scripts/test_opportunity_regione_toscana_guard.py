#!/usr/bin/env python3
from __future__ import annotations

import copy
from datetime import date

import opportunity_regione_toscana_guard as guard
import test_opportunity_audit_gap_fixes as audit_fixes

TODAY = date(2026, 8, 25)


def _candidate(age_days: int = 2) -> dict:
    published = date.fromordinal(TODAY.toordinal() - age_days)
    return {
        "title": "Avviso comunale di prova",
        "url": "https://www.regione.toscana.it/it/-/avviso-comunale-di-prova",
        "summary": "Stato: Aperto",
        "published_at": published.isoformat(),
        "age_days": age_days,
        "deadline_at": "2026-09-30",
    }


def test_audience_detection() -> None:
    assert guard._has_explicit_municipal_audience(
        "Beneficiari. Possono presentare domanda gli Enti locali della Toscana e gli Enti del Terzo settore."
    )
    assert not guard._has_explicit_municipal_audience(
        "Beneficiari. Possono presentare domanda le micro e piccole imprese della Toscana."
    )
    assert guard._has_explicit_municipal_audience(
        "Le Amministrazioni comunali possono presentare la propria manifestazione di interesse."
    )
    assert guard._has_explicit_municipal_audience(
        "Domande dei Comuni interessati entro le ore 12 del 17 ottobre 2026. Soggetti beneficiari."
    )


def test_recent_burt_date_wins_over_stale_editorial_date() -> None:
    text = "Pubblicato il 04.02.2026. Pubblicato su BURT il 16.09.2026."
    assert guard._publication_date(text) == date(2026, 9, 16)


def test_accounted_public_is_not_duplicated() -> None:
    candidate = _candidate()
    result = {
        "opportunities": [{"title": candidate["title"], "url": candidate["url"]}],
        "discoveryQueue": [],
        "coverageHold": [],
        "counts": {},
    }
    guard.apply(result, TODAY, candidates=[candidate])
    assert result["regionalCompleteness"]["status"] == "pass"
    assert result["regionalCompleteness"]["safetyNetAdded"] == 0
    assert result["discoveryQueue"] == []


def test_cross_source_market_identity_is_reconciled() -> None:
    candidate = {
        "title": "Mercati rionali: contributi ai Comuni per ammodernamento, ampliamento e riqualificazione",
        "url": "https://www.regione.toscana.it/it/-/mercati-rionali-contributi-ai-comuni-per-ammodernamento-ampliamento-e-riqualificazione",
        "summary": "Comuni della Regione Toscana",
        "published_at": "2026-08-23",
        "age_days": 2,
        "deadline_at": "2026-10-15",
    }
    result = {
        "opportunities": [
            {
                "title": "Avviso Mercati Rionali",
                "url": "https://www.sviluppo.toscana.it/bando/avviso-mercati-rionali/",
                "deadline_at": "2026-09-15",
                "rule_id": "st-mercati-rionali-2026",
            }
        ],
        "reviewQueue": [
            {
                "title": candidate["title"],
                "url": candidate["url"],
                "deadline_at": candidate["deadline_at"],
            }
        ],
        "discoveryQueue": [],
        "coverageHold": [],
        "counts": {},
    }
    guard.apply(result, TODAY, candidates=[copy.deepcopy(candidate)])
    assert result["regionalCompleteness"]["status"] == "pass"
    assert result["regionalCompleteness"]["safetyNetAdded"] == 0
    assert result["regionalCompleteness"]["unresolved"] == []
    assert result["counts"]["regionalUnresolved"] == 0


def test_cross_source_microzonation_identity_is_reconciled() -> None:
    candidate = {
        "title": "Studi di microzonazione sismica e analisi \"Condizioni limite per emergenza\": manifestazioni di interesse entro il 17 ottobre",
        "url": "https://www.regione.toscana.it/it/-/studi-di-microzonazione-sismica-e-analisi-condizioni-limite-per-emergenza-manifestazioni-di-interesse-dei-comuni-entro-il-17-ottobre",
        "summary": "Domande dei Comuni interessati",
        "published_at": "2026-09-16",
        "age_days": 5,
        "deadline_at": "2026-10-17",
    }
    result = {
        "opportunities": [{
            "rule_id": "rt-microzonazione-sismica-2026",
            "title": "Finanziamenti per studi di Microzonazione Sismica di livello 2 e 3",
            "url": "https://www.regione.toscana.it/it/-/finanziamenti-per-studi-di-microzonazione-sismica-di-livello-2-e-3",
            "deadline_at": "2026-10-17",
        }],
        "discoveryQueue": [],
        "coverageHold": [],
        "counts": {},
    }
    guard.apply(result, TODAY, candidates=[candidate])
    assert result["regionalCompleteness"]["status"] == "pass"
    assert result["regionalCompleteness"]["unresolved"] == []
    assert result["coverageHold"] == []


def test_missing_recent_candidate_enters_discovery() -> None:
    result = {"opportunities": [], "discoveryQueue": [], "coverageHold": [], "counts": {}}
    guard.apply(result, TODAY, candidates=[_candidate(age_days=2)])
    assert result["regionalCompleteness"]["status"] == "pass"
    assert result["regionalCompleteness"]["safetyNetAdded"] == 1
    assert result["regionalCompleteness"]["detectionTargetDays"] == 3
    assert result["regionalCompleteness"]["maxUnresolvedDetectionLagDays"] == 2
    assert result["regionalCompleteness"]["detectionTargetMisses"] == 0
    assert len(result["discoveryQueue"]) == 1
    assert result["coverageHold"] == []


def test_documented_non_municipal_rule_resolves_recent_candidate() -> None:
    candidate = {
        "title": "Contributi per realizzazione e potenziamento di impianti di trattamento dei rifiuti per il loro recupero",
        "url": "https://www.regione.toscana.it/it/-/contributi-per-la-realizzazione-e-potenziamento-di-impianti-di-trattamento.dei-rifiuti-per-il-loro-recupero",
        "summary": "Pr Fesr 2021-2027 · Economia Circolare - Privati",
        "published_at": "2026-09-10",
        "age_days": 8,
        "deadline_at": "2026-10-23",
    }
    result = {
        "opportunities": [],
        "reviewQueue": [{"title": candidate["title"], "url": candidate["url"]}],
        "discoveryQueue": [],
        "coverageHold": [],
        "counts": {},
    }
    guard.apply(result, date(2026, 9, 18), candidates=[copy.deepcopy(candidate)])

    regional = result["regionalCompleteness"]
    assert regional["status"] == "pass", regional
    assert regional["safetyNetAdded"] == 0
    assert regional["unresolved"] == []
    assert regional["overdue"] == []
    assert result["coverageHold"] == []
    assert result["discoveryQueue"] == []
    assert regional["documentedExcluded"][0]["rule_id"] == "rt-rifiuti-impianti-privati-2026"
    assert result["counts"]["regionalDocumentedExcluded"] == 1


def test_family_nidi_reopening_is_excluded_from_municipal_completeness() -> None:
    title = "Bando Nidi gratis 2026-2027 per i servizi educativi rivolto alle famiglie"
    url = "https://www.regione.toscana.it/it/-/bando-nidi-gratis-2026-2027-per-i-servizi-educativi-rivolto-alle-famiglie"
    detail = (
        "Riaperte le domande delle famiglie. "
        "I genitori/tutori presentano domanda mediante l'applicativo regionale."
    )
    assert guard._is_family_only_nidi_application(title, url, detail)
    slash_only_detail = "La domanda deve essere presentata dai genitori/tutori."
    assert guard._is_family_only_nidi_application(title, url, slash_only_detail)
    assert not guard._is_family_only_nidi_application(
        "Bando Nidi gratis 2026-2027 per i servizi educativi rivolto ai Comuni",
        "https://www.regione.toscana.it/it/-/bando-nidi-gratis-2026-2027-per-i-servizi-educativi-rivolto-ai-comuni",
        "I Comuni presentano adesione.",
    )

    candidate = {
        "title": title,
        "url": url,
        "summary": detail,
        "published_at": "2026-09-28",
        "age_days": 4,
        "deadline_at": "2026-10-26",
        "applicant_scope": "families_only",
    }
    result = {"opportunities": [], "discoveryQueue": [], "coverageHold": [], "counts": {}}
    guard.apply(result, date(2026, 10, 2), candidates=[candidate])
    regional = result["regionalCompleteness"]
    assert regional["status"] == "pass", regional
    assert regional["overdue"] == []
    assert regional["documentedExcluded"][0]["account_state"] == "documented_exclusion"
    assert "genitori/tutori" in regional["documentedExcluded"][0]["reason"]
    assert result["coverageHold"] == []
    assert result["discoveryQueue"] == []


def test_overdue_unresolved_candidate_blocks_publish() -> None:
    result = {"opportunities": [], "discoveryQueue": [], "coverageHold": [], "counts": {}}
    guard.apply(result, TODAY, candidates=[_candidate(age_days=guard.REVIEW_GRACE_DAYS + 1)])
    assert result["regionalCompleteness"]["status"] == "fail"
    assert result["regionalCompleteness"]["detectionTargetMisses"] == 1
    assert result["regionalCompleteness"]["maxUnresolvedDetectionLagDays"] == 4
    assert len(result["coverageHold"]) == 1
    assert result["coverageHold"][0]["source_id"] == "regione-toscana"


def test_existing_review_becomes_overdue_without_duplicate_discovery() -> None:
    candidate = _candidate(age_days=guard.REVIEW_GRACE_DAYS + 2)
    result = {
        "opportunities": [],
        "reviewQueue": [{"title": candidate["title"], "url": candidate["url"]}],
        "discoveryQueue": [],
        "coverageHold": [],
        "counts": {},
    }
    guard.apply(result, TODAY, candidates=[copy.deepcopy(candidate)])
    assert result["regionalCompleteness"]["status"] == "fail"
    assert result["regionalCompleteness"]["safetyNetAdded"] == 0
    assert result["regionalCompleteness"]["unresolved"][0]["account_state"] == "review"
    assert len(result["coverageHold"]) == 1


def test_final_reconciliation_removes_stale_regional_hold() -> None:
    """Replay of runs 42-44: detail recovery must invalidate the old hold."""
    candidate = {
        "title": "Mercati rionali: contributi ai Comuni",
        "url": "https://www.regione.toscana.it/it/-/mercati-rionali-contributi-ai-comuni-per-ammodernamento-ampliamento-e-riqualificazione",
        "summary": "Comuni della Regione Toscana",
        "published_at": "2026-09-02",
        "age_days": guard.REVIEW_GRACE_DAYS + 2,
        "deadline_at": "2026-09-15",
    }
    external_hold = {"coverage_id": "other-quality-gate", "reason": "must survive"}
    result = {
        "opportunities": [],
        "reviewQueue": [copy.deepcopy(candidate)],
        "discoveryQueue": [],
        "coverageHold": [external_hold],
        "counts": {},
    }
    guard.apply(result, date(2026, 9, 11), candidates=[copy.deepcopy(candidate)])
    assert result["regionalCompleteness"]["status"] == "fail"
    assert len(result["coverageHold"]) == 2

    result["opportunities"].append({
        "title": "Avviso Mercati Rionali",
        "url": "https://www.sviluppo.toscana.it/bando/avviso-mercati-rionali/",
        "deadline_at": "2026-09-15",
        "rule_id": "st-mercati-rionali-2026",
        "verification_status": "live_detail_revalidated",
    })
    guard.apply(result, date(2026, 9, 11), candidates=[copy.deepcopy(candidate)])

    assert result["regionalCompleteness"]["status"] == "pass", result
    assert result["regionalCompleteness"]["unresolved"] == []
    assert result["regionalCompleteness"]["overdue"] == []
    assert result["coverageHold"] == [external_hold]


def test_nidi_gratis_comuni_rule_clears_overdue_regional_hold() -> None:
    candidate = {
        "title": "Bando Nidi gratis 2026-2027 per i servizi educativi rivolto ai Comuni",
        "url": "https://www.regione.toscana.it/it/-/bando-nidi-gratis-2026-2027-per-i-servizi-educativi-rivolto-ai-comuni",
        "summary": "Comuni della Toscana · Stato: Aperto",
        "published_at": "2026-09-07",
        "age_days": 8,
        "deadline_at": "2026-09-25",
    }
    result = {
        "opportunities": [{
            **copy.deepcopy(candidate),
            "rule_id": "rt-nidi-gratis-comuni-reopening-2026-2027",
            "deadline_at": "2026-10-06",
        }],
        "reviewQueue": [copy.deepcopy(candidate)],
        "discoveryQueue": [],
        "coverageHold": [],
        "counts": {},
    }
    guard.apply(result, date(2026, 9, 15), candidates=[copy.deepcopy(candidate)])
    assert result["regionalCompleteness"]["status"] == "pass", result
    assert result["regionalCompleteness"]["overdue"] == []
    assert result["coverageHold"] == []


def test_rievocazioni_2027_documented_exclusion_is_edition_scoped() -> None:
    import opportunity_review_actions as review_actions
    candidate = {
        "title": "Sostegno alle manifestazioni di rievocazione storica anno 2027",
        "url": "https://www.regione.toscana.it/it/-/sostegno-alle-manifestazioni-di-rievocazione-storica-anno-2026",
        "published_at": "2026-12-23",
        "deadline_at": "2027-02-01",
        "age_days": 4,
    }
    external_hold = {"coverage_id": "other-quality-gate", "reason": "must survive"}
    result = {"opportunities": [], "reviewQueue": [copy.deepcopy(candidate)],
              "discoveryQueue": [], "coverageHold": [external_hold], "counts": {}}
    guard.apply(result, date(2026, 12, 27), candidates=[copy.deepcopy(candidate)])
    regional = result["regionalCompleteness"]
    assert regional["status"] == "pass", regional
    assert regional["overdue"] == []
    assert result["coverageHold"] == [external_hold]
    assert regional["documentedExcluded"][0]["rule_id"] == "rt-rievocazioni-storiche-2027-outside-versilia"
    assert review_actions.publication_exclusion({**candidate, "url": candidate["url"].replace("/it/-/", "/-/")})

    # Il permalink storico (2026) viene riusato. Un'altra edizione o un
    # termine diverso non deve ereditare l'esclusione, nemmeno a stesso URL.
    for changed in ({"title": candidate["title"].replace("2027", "2028"), "deadline_at": "2028-02-01"},
                    {"deadline_at": "2027-02-15"}, {"title": ""}, {"deadline_at": None}):
        other = {**candidate, **changed}
        assert review_actions.publication_exclusion(other) is None
        result = {"opportunities": [], "discoveryQueue": [], "coverageHold": [], "counts": {}}
        guard.apply(result, date(2026, 12, 27), candidates=[other])
        assert result["regionalCompleteness"]["status"] == "fail"
        assert len(result["coverageHold"]) == 1


def main() -> int:
    test_audience_detection()
    test_recent_burt_date_wins_over_stale_editorial_date()
    test_accounted_public_is_not_duplicated()
    test_cross_source_market_identity_is_reconciled()
    test_cross_source_microzonation_identity_is_reconciled()
    test_missing_recent_candidate_enters_discovery()
    test_family_nidi_reopening_is_excluded_from_municipal_completeness()
    test_documented_non_municipal_rule_resolves_recent_candidate()
    test_overdue_unresolved_candidate_blocks_publish()
    test_existing_review_becomes_overdue_without_duplicate_discovery()
    test_final_reconciliation_removes_stale_regional_hold()
    test_nidi_gratis_comuni_rule_clears_overdue_regional_hold()
    test_rievocazioni_2027_documented_exclusion_is_edition_scoped()
    assert audit_fixes.main() == 0
    print("Regione Toscana guard: 11 test PASS + audit gap contracts PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
