#!/usr/bin/env python3
"""Regression browser test for Ambiente/climate semantics and shared visual grammar."""
from __future__ import annotations

import argparse
from playwright.sync_api import sync_playwright


def select_metric(page, key: str, scope: str) -> None:
    button = page.locator(f'button[data-metric="{key}"]').first
    assert button.count() == 1, f'Missing {scope} metric button: {key}'
    button.evaluate('(el) => el.click()')
    page.wait_for_timeout(150)
    assert page.evaluate('1 + 1') == 2, f'Browser event loop stopped after selecting {key}'
    assert f'indicatore={key}' in page.url, (key, page.url)


def assert_tooltip_works(point) -> None:
    point.hover()
    tooltip = point.locator('.chart-tooltip')
    assert tooltip.count() == 1, 'Missing chart tooltip'
    assert tooltip.get_attribute('hidden') is None, 'Tooltip did not open on hover'


def assert_chart_pointer_tooltip(chart, point) -> None:
    chart_box = chart.bounding_box()
    dot_box = point.locator('.chart-dot').bounding_box()
    assert chart_box and dot_box, 'Missing chart/dot geometry'
    chart.hover(position={
        'x': dot_box['x'] + dot_box['width'] / 2 - chart_box['x'],
        'y': dot_box['y'] + dot_box['height'] / 2 - chart_box['y'],
    })
    assert chart.locator('.chart-tooltip:not([hidden])').count() == 1, 'Historical pointer tooltip did not open'


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', default='http://127.0.0.1:8123')
    args = parser.parse_args()
    base = args.base_url.rstrip('/')

    sequence = [
        'recycling',
        'climateTemperatureTrend50y',
        'climatePrecipitationTrend50y',
        'landUse',
        'floodExposure',
        'landslideExposure',
        'climateTminTrend',
        'climateTmaxTrend',
        'recycling',
    ]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1500, 'height': 1000})
        page.set_default_timeout(7000)
        errors: list[str] = []
        page.on('pageerror', lambda exc: errors.append(str(exc)))

        page.goto(f'{base}/confronta/ambiente/', wait_until='networkidle')
        for key in sequence:
            select_metric(page, key, 'Ambiente')
            assert page.locator('#compare-definition h2').count() == 1

        # Climate uses the same current/history grammar and the same chart surfaces
        # as the other indicators, while remaining ranking-free.
        select_metric(page, 'climateTemperatureTrend50y', 'Ambiente')
        shell = page.locator('[data-ov-climate-shell="compare-climateTemperatureTrend50y"]')
        shell.wait_for(state='visible')
        assert page.locator('#compare-definition h2').inner_text() == 'Temperatura media annua'
        assert '2025' in page.locator('#compare-definition').inner_text()
        assert shell.locator('[data-ov-climate-view="current"]').count() == 1
        assert shell.locator('[data-ov-climate-view="history"]').count() == 1
        assert shell.locator('[data-ov-climate-pane="current"] > .topic-bars').count() == 1, 'Current climate view must use the shared topic-bars surface'
        assert shell.locator('.ov-climate-current-row').count() == 7
        assert shell.locator('.bar-rank, .ux-bar-rank').count() == 0, 'Climate current view must not contain rankings'
        assert 'Nessuna graduatoria' in shell.inner_text()

        # Riferimento di contesto (metodo diverso): presente solo quando lo snapshot del bot è nel catalogo.
        # Valori trascritti dal rapporto LaMMA 2025, dalla scheda ISPRA e dal Rapporto SNPA; Versilia dalle serie del sito.
        has_context = page.evaluate("""async () => {
          const site = await fetch(new URL('../../data/site-data.json', location.href)).then(r => r.json());
          return Boolean(site.metrics.climateTemperatureTrend50y.meta.contextBenchmark);
        }""")
        bench = page.locator('#compare-benchmark')
        expected_context = {
            'climateTemperatureTrend50y': ('+1,27 °C', '+1,11 °C', '+1,03 °C'),
            'climatePrecipitationTrend50y': ('+17%', '+20%', '+1%'),
            'climateTminTrend': ('+1,46 °C', '+1,10 °C', '+1,05 °C'),
            'climateTmaxTrend': ('+1,14 °C', '+1,14 °C', '+1,01 °C'),
        }
        for key, values in expected_context.items():
            select_metric(page, key, 'Ambiente')
            page.locator(f'[data-ov-climate-shell="compare-{key}"]').wait_for(state='visible')
            if not has_context:
                assert not bench.is_visible() or not bench.inner_text().strip(), f'{key}: confronto mostrato senza riferimento'
                continue
            block = bench.locator(f'[data-ov-climate-context="{key}"]')
            block.wait_for(state='visible')
            text = block.inner_text()
            overline = block.locator('.overline').inner_text().lower()
            assert overline == 'riferimento di contesto · metodo diverso' and 'non confronto omogeneo' in text, (overline, text)
            cards = [c.inner_text() for c in block.locator('.benchmark-card strong').all()]
            assert cards == list(values), (key, cards)
            assert block.locator('a[href^="https://"]').count() >= 1
        select_metric(page, 'climateTemperatureTrend50y', 'Ambiente')
        shell.wait_for(state='visible')

        shell.locator('[data-ov-climate-view="history"]').click()
        assert shell.locator('[data-ov-climate-pane="history"] > .ux-history-card').is_visible(), 'Climate history must use the shared history card surface'
        chart = shell.locator('.ov-climate-compare-lines')
        assert chart.is_visible()
        assert chart.locator('.trend').count() == 7
        assert 'has-selection' not in (chart.get_attribute('class') or '')
        assert 'Seleziona un comune' in shell.locator('.ux-history-summary').inner_text()
        shell.locator('[data-climate-select="camaiore"]').click()
        assert 'trend 1975–2025' in shell.locator('.ux-history-summary').inner_text()
        assert 'has-selection' in (chart.get_attribute('class') or '')
        selected_points = chart.locator('[data-climate-series="camaiore"] .chart-point')
        assert selected_points.locator('.is-tooltip-disabled').count() == 0
        compare_point = selected_points.first
        assert_tooltip_works(compare_point)
        other_point = chart.locator('[data-climate-series="viareggio"] .chart-point').first
        assert 'is-tooltip-disabled' in (other_point.get_attribute('class') or '')

        # Tmin/Tmax current values use real 2025 data and their history/trend now
        # covers the same 1975-2025 50-year window as mean temperature and rain.
        select_metric(page, 'climateTminTrend', 'Ambiente')
        tmin_shell = page.locator('[data-ov-climate-shell="compare-climateTminTrend"]')
        tmin_shell.wait_for(state='visible')
        assert '2025' in page.locator('#compare-definition').inner_text()
        assert '1975–2025' in tmin_shell.inner_text()
        assert tmin_shell.locator('.ov-climate-current-row').count() == 7
        assert tmin_shell.locator('.bar-rank, .ux-bar-rank').count() == 0
        tmin_shell.locator('[data-ov-climate-view="current"]').click()
        assert tmin_shell.locator('[data-ov-climate-pane="current"]').is_visible(), 'Tmin current pane did not open'
        current_row = tmin_shell.locator('.ov-climate-current-row').first
        current_row.hover()
        current_tip = current_row.locator('.ov-climate-current-tooltip')
        assert current_tip.count() == 1 and current_tip.get_attribute('hidden') is None, 'Tmin current tooltip did not open'
        tmin_shell.locator('[data-ov-climate-view="history"]').click()
        assert tmin_shell.locator('.chart-point[aria-label*="1975"]').count() >= 7, 'Tmin history must contain 1975 for all towns'
        assert tmin_shell.locator('.chart-point[aria-label*="2025"]').count() >= 7, 'Tmin history must contain 2025 for all towns'
        tmin_chart = tmin_shell.locator('.ov-climate-compare-lines')
        assert 'has-selection' not in (tmin_chart.get_attribute('class') or '')
        assert 'Seleziona un comune' in tmin_shell.locator('.ux-history-summary').inner_text()
        tmin_shell.locator('[data-climate-select="camaiore"]').click()
        assert 'has-selection' in (tmin_chart.get_attribute('class') or '')
        assert tmin_chart.locator('[data-climate-series="camaiore"] .chart-point.is-tooltip-disabled').count() == 0
        assert_chart_pointer_tooltip(tmin_chart, tmin_chart.locator('[data-climate-series="camaiore"] .chart-point').nth(25))
        assert 'is-tooltip-disabled' in (tmin_chart.locator('[data-climate-series="massarosa"] .chart-point').first.get_attribute('class') or '')
        assert 'Trend lineare 1975–2025' in tmin_shell.inner_text()

        # Town climate page: current annual value + Versilia benchmark card, but no
        # ranking. Historical chart has sparse years, 50-year trend and tooltip.
        page.goto(
            f'{base}/comuni/camaiore/?tema=ambiente&indicatore=climateTmaxTrend',
            wait_until='networkidle',
        )
        town_shell = page.locator('[data-ov-climate-shell="town-climateTmaxTrend-camaiore"]')
        town_shell.wait_for(state='visible')
        primary = page.locator('.town-metric-primary')
        assert '19,49 °C' in primary.inner_text(), primary.inner_text()
        assert '2025' in primary.inner_text()

        versilia = page.locator('.versilia-position')
        assert versilia.is_visible(), 'Climate town page must retain the Versilia comparison card'
        versilia_text = versilia.inner_text()
        versilia_lower = versilia_text.lower()
        assert 'rispetto alla versilia' in versilia_lower, versilia_text
        assert 'media semplice dei 7 comuni' in versilia_lower, versilia_text
        assert 'ordine del valore' not in versilia_lower, versilia_text
        assert '2025' in versilia_text, versilia_text
        assert town_shell.locator('.bar-rank, .ux-bar-rank').count() == 0

        town_shell.locator('[data-ov-climate-view="history"]').click()
        assert town_shell.locator('.ov-climate-town-trend').is_visible()
        assert town_shell.locator('.chart-line').is_visible()
        assert 'Non è la temperatura più alta raggiunta nell’anno' in town_shell.inner_text()
        assert 'Trend lineare 1975–2025' in town_shell.inner_text()
        assert 'Trend medio per decennio' in town_shell.inner_text()
        assert town_shell.locator('.chart-point[aria-label*="1975"]').count() >= 1
        assert town_shell.locator('.chart-point[aria-label*="2025"]').count() >= 1
        year_labels = town_shell.locator('.trend-chart svg > text.chart-label:not(.chart-y-label)').count()
        assert year_labels < 15, f'Too many year labels: {year_labels}'
        town_point = town_shell.locator('.trend-chart .chart-point').first
        assert_tooltip_works(town_point)

        # Risk detail remains conditional outside climate.
        page.goto(
            f'{base}/comuni/viareggio/?tema=ambiente&indicatore=landUse',
            wait_until='networkidle',
        )
        for key in sequence:
            select_metric(page, key, 'town')
            assert page.locator('.town-metric-primary').count() == 1
            deep = page.locator('.topic-deep-dive')
            inline_risk = page.locator('#town-topic .history-panel .composite-fixed-detail.a5-town-inline-detail')
            if key in {'floodExposure', 'landslideExposure'}:
                assert inline_risk.count() == 1 and inline_risk.is_visible(), f'Inline risk detail not visible for {key}'
                assert deep.count() == 0 or not deep.is_visible(), f'Legacy duplicate risk detail visible for {key}'
            elif deep.count():
                assert not deep.is_visible(), f'Risk detail incorrectly visible for {key}'

        assert not errors, f'Browser page errors: {errors}'
        browser.close()

    print('Climate interaction regression OK: shared surfaces, Tmin/Tmax 1975-2025, working tooltips, Versilia benchmark, 50-year trends, no rankings')


if __name__ == '__main__':
    main()
