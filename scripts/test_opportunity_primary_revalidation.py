#!/usr/bin/env python3
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from unittest.mock import patch

import opportunity_daily_refresh_revalidated as revalidation


def _entry(url: str) -> dict:
    return {
        "coverage_id": "test-primary",
        "source_id": "test-source",
        "title": "Fonte primaria di test",
        "url": url,
        "required_terms": ["termine alfa", "30 settembre 2026"],
        "evidence_verified_at": "2026-08-01",
        "allow_recent_evidence_fallback": True,
    }


def _test_direct_pdf_revalidation() -> None:
    entry = _entry("https://example.test/bando.pdf")
    original_loader = revalidation.pdf_evidence.fetch_pdf_text
    try:
        revalidation.pdf_evidence.fetch_pdf_text = lambda *args, **kwargs: (
            "Documento ufficiale. Termine alfa. Scadenza 30 settembre 2026."
        )
        ok, status, error = revalidation.verify_entry_resilient(
            entry,
            date(2026, 9, 1),
            live=True,
            fallback_max_days=7,
        )
    finally:
        revalidation.pdf_evidence.fetch_pdf_text = original_loader
    assert ok is True, error
    assert status == "live", status
    assert error is None


def _fake_verify(entry, today, *, detail_payloads=None, live=True, fallback_max_days=7):
    if detail_payloads:
        payload = detail_payloads[str(entry.get("url"))].casefold()
        missing = [term for term in entry.get("required_terms") or [] if term.casefold() not in payload]
        if not missing:
            return True, "live", None
        return False, "failed", "termini obbligatori non trovati"
    return False, "failed", "HTTP 403 dal trasporto bot"


def _test_html_browser_fallback_rechecks_terms() -> None:
    entry = _entry("https://example.test/bando")
    original_verify = revalidation._ORIGINAL_VERIFY
    original_fetch = revalidation._fetch_browser_html
    original_playwright = revalidation._fetch_playwright_text
    try:
        revalidation._ORIGINAL_VERIFY = _fake_verify
        revalidation._fetch_browser_html = lambda url, timeout=30, attempts=3: (
            "<html><body>Termine alfa · 30 settembre 2026</body></html>"
        )
        revalidation._fetch_playwright_text = lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("Chromium non deve essere chiamato se il fetch HTTP è sufficiente")
        )
        ok, status, error = revalidation.verify_entry_resilient(
            entry,
            date(2026, 9, 1),
            live=True,
            fallback_max_days=7,
        )
    finally:
        revalidation._ORIGINAL_VERIFY = original_verify
        revalidation._fetch_browser_html = original_fetch
        revalidation._fetch_playwright_text = original_playwright
    assert ok is True, error
    assert status == "live", status
    assert error is None


def _test_playwright_fallback_rechecks_terms() -> None:
    entry = _entry("https://example.test/dynamic")
    original_verify = revalidation._ORIGINAL_VERIFY
    original_fetch = revalidation._fetch_browser_html
    original_playwright = revalidation._fetch_playwright_text
    try:
        revalidation._ORIGINAL_VERIFY = _fake_verify
        revalidation._fetch_browser_html = lambda *args, **kwargs: "pagina intermedia senza evidenza"
        revalidation._fetch_playwright_text = lambda *args, **kwargs: (
            "Pagina resa da Chromium: termine alfa · 30 settembre 2026"
        )
        ok, status, error = revalidation.verify_entry_resilient(
            entry,
            date(2026, 9, 1),
            live=True,
            fallback_max_days=7,
        )
    finally:
        revalidation._ORIGINAL_VERIFY = original_verify
        revalidation._fetch_browser_html = original_fetch
        revalidation._fetch_playwright_text = original_playwright
    assert ok is True, error
    assert status == "live", status
    assert error is None


def _test_official_alternate_rechecks_same_terms() -> None:
    entry = _entry("https://primary.example.test/pda")
    entry["coverage_id"] = "life-2026-cet-pda"
    entry["required_terms"] = ["LIFE-2026-CET-PDA", "Open", "16 September 2026"]
    original_verify = revalidation._ORIGINAL_VERIFY
    original_fetch = revalidation._fetch_browser_html
    original_playwright = revalidation._fetch_playwright_text
    calls: list[str] = []

    def browser_fetch(url: str, timeout: int = 30, attempts: int = 3) -> str:
        calls.append(url)
        return "pagina senza evidenza sufficiente"

    def rendered(url: str, timeout_ms: int = 45_000) -> str:
        calls.append(url)
        if "funding-tenders" in url:
            return "LIFE-2026-CET-PDA · Open · 16 September 2026"
        return "pagina primaria senza evidenza sufficiente"

    try:
        revalidation._ORIGINAL_VERIFY = _fake_verify
        revalidation._fetch_browser_html = browser_fetch
        revalidation._fetch_playwright_text = rendered
        ok, status, error = revalidation.verify_entry_resilient(
            entry,
            date(2026, 9, 1),
            live=True,
            fallback_max_days=7,
        )
    finally:
        revalidation._ORIGINAL_VERIFY = original_verify
        revalidation._fetch_browser_html = original_fetch
        revalidation._fetch_playwright_text = original_playwright

    assert ok is True, error
    assert status == "live", status
    assert error is None
    assert any("funding-tenders" in url for url in calls), calls


def _test_pcm_html_alternate_rechecks_same_terms() -> None:
    entry = _entry("https://primary.example.test/capitale-mare")
    entry["coverage_id"] = "pcm-capitale-mare-2027"
    entry["required_terms"] = ["capitale italiana del mare", "comuni costieri", "30 settembre 2026"]
    original_verify = revalidation._ORIGINAL_VERIFY
    original_fetch = revalidation._fetch_browser_html
    original_playwright = revalidation._fetch_playwright_text

    def browser_fetch(url: str, timeout: int = 30, attempts: int = 3) -> str:
        if "statocitta.pcm.gov.it" in url:
            return "Capitale italiana del mare 2027 · Comuni costieri · 30 settembre 2026"
        return "pagina primaria senza evidenza sufficiente"

    try:
        revalidation._ORIGINAL_VERIFY = _fake_verify
        revalidation._fetch_browser_html = browser_fetch
        revalidation._fetch_playwright_text = lambda *args, **kwargs: "pagina primaria senza evidenza sufficiente"
        ok, status, error = revalidation.verify_entry_resilient(
            entry,
            date(2026, 9, 1),
            live=True,
            fallback_max_days=7,
        )
    finally:
        revalidation._ORIGINAL_VERIFY = original_verify
        revalidation._fetch_browser_html = original_fetch
        revalidation._fetch_playwright_text = original_playwright

    assert ok is True, error
    assert status == "live", status
    assert error is None


def _test_pcm_pdf_alternate_rechecks_same_terms() -> None:
    entry = _entry("https://primary.example.test/bando-8")
    entry["coverage_id"] = "pcm-pari-tratta-bando-8-2026"
    entry["required_terms"] = ["Bando n. 8/2026", "enti locali", "30 settembre 2026"]
    original_verify = revalidation._ORIGINAL_VERIFY
    original_fetch = revalidation._fetch_browser_html
    original_playwright = revalidation._fetch_playwright_text
    original_pdf = revalidation.pdf_evidence.fetch_pdf_text

    try:
        revalidation._ORIGINAL_VERIFY = _fake_verify
        revalidation._fetch_browser_html = lambda *args, **kwargs: "pagina primaria senza evidenza sufficiente"
        revalidation._fetch_playwright_text = lambda *args, **kwargs: "pagina primaria senza evidenza sufficiente"
        revalidation.pdf_evidence.fetch_pdf_text = lambda *args, **kwargs: (
            "Bando n. 8/2026 · enti locali · termine 30 settembre 2026"
        )
        ok, status, error = revalidation.verify_entry_resilient(
            entry,
            date(2026, 9, 1),
            live=True,
            fallback_max_days=7,
        )
    finally:
        revalidation._ORIGINAL_VERIFY = original_verify
        revalidation._fetch_browser_html = original_fetch
        revalidation._fetch_playwright_text = original_playwright
        revalidation.pdf_evidence.fetch_pdf_text = original_pdf

    assert ok is True, error
    assert status == "live", status
    assert error is None


def _test_verified_detail_uses_direct_evidence_after_listing_loss() -> None:
    entry = {
        "rule_id": "mic-jazz-2027",
        "source_id": "mic-spettacolo",
        "title": "Bando per la promozione della musica Jazz 2027",
        "url": "https://example.test/jazz",
        "required_terms": ["autonomie territoriali", "10 settembre 2026", "16:00", "35 mila euro"],
    }
    original_fetch = revalidation._fetch_browser_html
    original_playwright = revalidation._fetch_playwright_text
    try:
        revalidation._fetch_browser_html = lambda *args, **kwargs: "pagina indice/intermedia senza il bando"
        revalidation._fetch_playwright_text = lambda *args, **kwargs: (
            "Bando musica jazz. Autonomie territoriali. 35 mila euro. "
            "Domande entro le ore 16:00 del 10 settembre 2026."
        )
        text = revalidation.verified_detail_text_resilient(
            revalidation.daily.radar.radar,
            entry,
            None,
            True,
        )
    finally:
        revalidation._fetch_browser_html = original_fetch
        revalidation._fetch_playwright_text = original_playwright
    assert text is not None
    assert "10 settembre 2026" in text


def _test_verified_detail_does_not_weaken_required_terms() -> None:
    entry = {
        "rule_id": "mic-jazz-2027",
        "source_id": "mic-spettacolo",
        "title": "Bando per la promozione della musica Jazz 2027",
        "url": "https://example.test/jazz",
        "required_terms": ["autonomie territoriali", "10 settembre 2026", "16:00", "35 mila euro"],
    }
    original_fetch = revalidation._fetch_browser_html
    original_playwright = revalidation._fetch_playwright_text
    try:
        revalidation._fetch_browser_html = lambda *args, **kwargs: "pagina senza termini"
        revalidation._fetch_playwright_text = lambda *args, **kwargs: "ancora senza evidenza completa"
        text = revalidation.verified_detail_text_resilient(
            revalidation.daily.radar.radar,
            entry,
            None,
            True,
        )
    finally:
        revalidation._fetch_browser_html = original_fetch
        revalidation._fetch_playwright_text = original_playwright
    assert text is None


def _test_dimore_official_alternate_rechecks_same_terms() -> None:
    catalog_path = Path(__file__).resolve().parents[1] / "data/opportunity-audit-fixes-v1.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    entry = next(row for row in catalog["verifiedEntries"] if row["coverage_id"] == "mlps-dimore-2026")
    alternate = "https://pninclusione21-27.lavoro.gov.it/avvisi/dimore"
    today = date(2026, 12, 12)
    complete = "<p>D.I.Mo.R.E.</p><p>Comuni e Ambiti Territoriali Sociali</p><p>23:59 del 5 marzo 2027</p>"

    with patch.object(revalidation, "_fetch_official_payload", return_value=complete) as fetch:
        assert revalidation.verify_entry_resilient(entry, today) == (True, "live", None)
        fetch.assert_called_once_with(alternate)

    for missing in entry["required_terms"]:
        incomplete = complete.replace(missing, "")
        with (
            patch.object(revalidation, "_fetch_official_payload", return_value=incomplete),
            patch.object(revalidation, "_fetch_playwright_text", return_value=incomplete),
        ):
            errors: list[str] = []
            assert revalidation._verify_official_alternates(entry, today, errors) is None, missing
            assert errors


def _test_dimore_pdf_fallback_uses_full_notice_and_preserves_gate() -> None:
    catalog_path = Path(__file__).resolve().parents[1] / "data/opportunity-audit-fixes-v1.json"
    entry = next(row for row in json.loads(catalog_path.read_text(encoding="utf-8"))["verifiedEntries"]
                 if row["coverage_id"] == "mlps-dimore-2026")
    today = date(2026, 12, 26)
    pn_pdf, ministerial_pdf = revalidation._DIMORE_PDF_URLS
    assert revalidation._is_pdf_url(pn_pdf)
    assert revalidation._is_pdf_url(ministerial_pdf)
    assert not revalidation._is_pdf_url("https://example.test/download.php?file=other.pdf")
    complete = "D.I.Mo.R.E. Comuni e Ambiti Territoriali Sociali. 23:59 del 5 marzo 2027."
    incomplete_html = "Accesso negato"

    def check_payload(text):
        def loader(url, *, max_pages, max_chars):
            assert max_pages >= 32 and max_chars >= 100000
            if url == pn_pdf:
                raise OSError("HTTP 403 sul PDF PN")
            assert url == ministerial_pdf
            return text
        with (
            patch.object(revalidation, "_fetch_browser_html", return_value=incomplete_html),
            patch.object(revalidation, "_fetch_playwright_text", return_value=incomplete_html),
            patch.object(revalidation.pdf_evidence, "fetch_pdf_text", side_effect=loader) as fetch,
        ):
            errors = []
            result = revalidation._verify_official_alternates(entry, today, errors)
            assert [call.args[0] for call in fetch.call_args_list] == [pn_pdf, ministerial_pdf]
            return result

    assert check_payload(complete) == (True, "live", None)
    for term in entry["required_terms"]:
        assert check_payload(complete.replace(term, "")) is None, term
    assert check_payload(incomplete_html) is None

    # La finestra estesa resta limitata all'avviso, non agli altri PDF.
    with patch.object(revalidation.pdf_evidence, "fetch_pdf_text", return_value="") as fetch:
        revalidation._fetch_official_payload("https://example.test/other.pdf")
        fetch.assert_called_once_with("https://example.test/other.pdf", max_pages=24, max_chars=120000)


def _test_design_fund_official_alternate_rechecks_same_facts() -> None:
    catalog_path = Path(__file__).resolve().parents[1] / "data/opportunity-audit-fixes-v1.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    entry = next(row for row in catalog["verifiedEntries"] if row["coverage_id"] == "auto-571b3ac4bf027071")
    alternate = "https://dait.interno.gov.it/finanza-locale/notizie/comunicato-del-27-novembre-2026"
    today = date(2026, 12, 13)
    terms = ["23:59 del 15 gennaio 2027", "completato le relative attività di progettazione", "26 novembre 2026"]
    complete = "<p>" + "</p><p>".join(terms) + "</p>"

    with patch.object(revalidation, "_fetch_official_payload", return_value=complete) as fetch:
        assert revalidation.verify_entry_resilient(entry, today) == (True, "live", None)
        fetch.assert_called_once_with(alternate)

    for missing in terms:
        incomplete = complete.replace(missing, "")
        with (
            patch.object(revalidation, "_fetch_official_payload", return_value=incomplete),
            patch.object(revalidation, "_fetch_playwright_text", return_value=incomplete),
        ):
            errors: list[str] = []
            assert revalidation._verify_official_alternates(entry, today, errors) is None, missing
            assert errors

    assert entry["required_terms"] == [terms[0], "completato le attività di progettazione", terms[2]]


def _test_no_gate_weakening() -> None:
    entry = _entry("https://example.test/bando")
    original_verify = revalidation._ORIGINAL_VERIFY
    original_fetch = revalidation._fetch_browser_html
    original_playwright = revalidation._fetch_playwright_text

    def always_fail(entry, today, *, detail_payloads=None, live=True, fallback_max_days=7):
        if detail_payloads:
            return False, "failed", "termini obbligatori non trovati"
        return False, "failed", "fonte primaria non verificabile"

    try:
        revalidation._ORIGINAL_VERIFY = always_fail
        revalidation._fetch_browser_html = lambda *args, **kwargs: "<html><body>contenuto diverso</body></html>"
        revalidation._fetch_playwright_text = lambda *args, **kwargs: "contenuto reso ma ancora privo dei termini"
        ok, status, error = revalidation.verify_entry_resilient(
            entry,
            date(2026, 9, 1),
            live=True,
            fallback_max_days=7,
        )
    finally:
        revalidation._ORIGINAL_VERIFY = original_verify
        revalidation._fetch_browser_html = original_fetch
        revalidation._fetch_playwright_text = original_playwright
    assert ok is False
    assert status == "failed"
    assert error


def _test_entrypoint_delegation() -> None:
    original_main = revalidation.daily.main
    original_verify = revalidation.daily.radar.core.verify_entry
    original_detail = revalidation.v03_post._verified_text
    observed: dict[str, bool] = {}

    def fake_daily_main() -> int:
        observed["verify_patched"] = revalidation.daily.radar.core.verify_entry is revalidation.verify_entry_resilient
        observed["detail_patched"] = revalidation.v03_post._verified_text is revalidation.verified_detail_text_resilient
        return 0

    try:
        revalidation.daily.main = fake_daily_main
        assert revalidation.main() == 0
    finally:
        revalidation.daily.main = original_main
        revalidation.daily.radar.core.verify_entry = original_verify
        revalidation.v03_post._verified_text = original_detail

    assert observed.get("verify_patched") is True
    assert observed.get("detail_patched") is True
    assert revalidation.daily.radar.core.verify_entry is original_verify
    assert revalidation.v03_post._verified_text is original_detail


def main() -> int:
    _test_direct_pdf_revalidation()
    _test_html_browser_fallback_rechecks_terms()
    _test_playwright_fallback_rechecks_terms()
    _test_official_alternate_rechecks_same_terms()
    _test_pcm_html_alternate_rechecks_same_terms()
    _test_pcm_pdf_alternate_rechecks_same_terms()
    _test_verified_detail_uses_direct_evidence_after_listing_loss()
    _test_verified_detail_does_not_weaken_required_terms()
    _test_dimore_official_alternate_rechecks_same_terms()
    _test_dimore_pdf_fallback_uses_full_notice_and_preserves_gate()
    _test_design_fund_official_alternate_rechecks_same_facts()
    _test_no_gate_weakening()
    _test_entrypoint_delegation()
    print("Riconferma fonti primarie Radar: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
