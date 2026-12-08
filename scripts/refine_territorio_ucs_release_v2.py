#!/usr/bin/env python3
"""Runner robusto del refiner v1.36 sui renderer generati dalla pipeline canonica."""
from __future__ import annotations

import refine_territorio_ucs_release as base


COUNT_LAYOUT_MARKER = "/* OV TERRITORIAL COUNT OVERLAP FIX v1.36.0 */"
COUNT_LAYOUT_CSS = r'''/* OV TERRITORIAL COUNT OVERLAP FIX v1.36.0 */
/*
 * La grammatica condivisa assegna a .versilia-position > div una griglia a due
 * colonne. Il box categoriale DEGURBA non è un benchmark numerico: deve avere
 * etichette e valori in flusso verticale, senza collisioni anche nei pannelli
 * comunali stretti.
 */
.versilia-position > .classification-overview-counts{
  display:grid!important;
  grid-template-columns:minmax(0,1fr)!important;
  align-items:start!important;
  gap:4px!important;
  min-width:0!important;
  margin-top:4px!important;
  padding-top:12px!important;
}
.versilia-position > .classification-overview-counts > span{
  display:block!important;
  min-width:0!important;
  margin:0!important;
  color:var(--muted,#667169)!important;
  font-size:.72rem!important;
  font-weight:720!important;
  line-height:1.35!important;
  text-transform:uppercase!important;
  letter-spacing:.04em!important;
}
.versilia-position > .classification-overview-counts > span:not(:first-child){
  margin-top:10px!important;
}
.versilia-position > .classification-overview-counts > b{
  display:block!important;
  position:static!important;
  min-width:0!important;
  margin:0!important;
  color:var(--ink)!important;
  font-family:var(--font-geist-mono),monospace!important;
  font-size:20px!important;
  font-weight:820!important;
  letter-spacing:-.035em!important;
  line-height:1.25!important;
  text-align:left!important;
  white-space:normal!important;
  overflow-wrap:anywhere!important;
  word-break:normal!important;
}
@media(max-width:760px){
  .versilia-position > .classification-overview-counts > b{font-size:18px!important}
}
'''


def insert_after_in_block(source: str, start_marker: str, end_marker: str, needle: str, insertion: str, label: str) -> str:
    start = source.find(start_marker)
    end = source.find(end_marker, start + len(start_marker))
    if start < 0 or end < 0:
        raise RuntimeError(f"v1.36 refine v2: blocco {label} non trovato.")
    block = source[start:end]
    if block.count(needle) != 1:
        raise RuntimeError(f"v1.36 refine v2: {label} non patchabile ({block.count(needle)} occorrenze).")
    block = block.replace(needle, needle + "\n" + insertion.rstrip(), 1)
    return source[:start] + block + source[end:]


def robust_patch_visual_grammar() -> None:
    source = base.VISUAL_GRAMMAR.read_text(encoding="utf-8")
    if base.GRAMMAR_MARKER in source:
        return

    bypass = "    /* OV TERRITORIO UCS VISUAL-GRAMMAR BYPASS v1.36.0 */\n    if (container.closest('[data-land-cover-compare-shell]')) return;"
    if source.count(bypass) != 1:
        raise RuntimeError(f"v1.36 refine v2: bypass UCS atteso una volta, trovato {source.count(bypass)}.")
    source = source.replace(bypass, f"    {base.GRAMMAR_MARKER}", 1)

    selection_insert = """    if (type === 'landCoverProfile') {
      const mode=container?.dataset?.landCoverMode||'profile';
      if (mode === 'transformation') return { value:row?.transformation?.changedPct, unit:'percent' };
      const category=container?.dataset?.landCoverCategory||'artificialized';
      const year=Number(container?.dataset?.landCoverYear)||2019;
      const unit=container?.dataset?.landCoverUnit||'percent';
      const index=(metric?.landCoverYears||[]).indexOf(year);
      const series=row?.coverSeries?.[category]||{};
      const values=unit==='hectares'?(series.ha||[]):unit==='builtShare'?(series.builtPct||series.pct||[]):(series.pct||[]);
      return { value:index>=0?values[index]:null, unit:unit==='builtShare'?'percent':unit };
    }
    if (type === 'forestCoverIndex') {
      const unit=container?.dataset?.forestCoverUnit||'percent';
      return { value:unit==='hectares'?row?.forestAreaHa:row?.forestCoverPct, unit };
    }"""
    source = insert_after_in_block(
        source,
        "  function compositeSelectionFor(container, metric, row) {",
        "  function compositeAggregateFor(container, metric) {",
        "    const type = metric?.meta?.compositeType;",
        selection_insert,
        "selezione composita canonica",
    )

    aggregate_insert = """    if (type === 'landCoverProfile') {
      const mode=container?.dataset?.landCoverMode||'profile';
      if (mode === 'transformation') return { value:metric?.aggregate?.transformation?.changedPct, label:'Versilia · trasformazione 2007→2019', unit:'percent' };
      const category=container?.dataset?.landCoverCategory||'artificialized';
      const year=Number(container?.dataset?.landCoverYear)||2019;
      const unit=container?.dataset?.landCoverUnit||'percent';
      const index=(metric?.landCoverYears||[]).indexOf(year);
      const series=metric?.aggregate?.coverSeries?.[category]||{};
      if (unit === 'hectares') return { value:null, label:'Versilia · totale mostrato separatamente', unit };
      if (unit === 'builtShare' && series.builtPct) return { value:index>=0?series.builtPct[index]:null, label:'Versilia · quota sul costruito', unit:'percent' };
      return { value:index>=0?(series.pct||[])[index]:null, label:'Versilia · quota ponderata', unit:unit==='builtShare'?'percent':unit };
    }
    if (type === 'forestCoverIndex') {
      const unit=container?.dataset?.forestCoverUnit||'percent';
      if (unit === 'hectares') return { value:null, label:'Versilia · totale mostrato separatamente', unit };
      return { value:metric?.aggregate?.forestCoverPct, label:'Versilia · Indice di Boscosità', unit };
    }"""
    source = insert_after_in_block(
        source,
        "  function compositeAggregateFor(container, metric) {",
        "  function enhanceComparison(container) {",
        "    const type = metric?.meta?.compositeType;",
        aggregate_insert,
        "aggregato composito canonico",
    )

    source = base.replace_in_block(
        source,
        "  function enhanceComparison(container) {",
        "  function enhance() {",
        "    const aggregate = compositeAggregate || aggregateFor(metric, normalized);",
        "    const aggregate = metricKey === 'statisticalCoastlineLength' ? {value:null,label:'Totale Versilia mostrato separatamente'} : (compositeAggregate || aggregateFor(metric, normalized));",
        "riferimento confronto litoranea",
    )

    coast_delta_anchor = "    const key = metricKey || metric?.meta?.key || '';"
    coast_delta_insert = """    if (key === 'statisticalCoastlineLength') {
      const total=finite(metric?.aggregate?.value);
      if (total === null || total <= 0) return { headline:'n.d.', direction:'quota non disponibile', compact:'quota non disponibile' };
      const share=local/total*100;
      const formattedShare=number1.format(share);
      return {
        headline:`${formattedShare}%`,
        direction:'della linea litoranea statistica della Versilia',
        compact:`${formattedShare}% della linea litoranea statistica della Versilia`,
        overline:'Quota sulla linea litoranea statistica',
        note:`Totale Versilia ${number2.format(total)} km`,
      };
    }"""
    source = insert_after_in_block(
        source,
        "  function deltaFor(metric, row, metricKey = '') {",
        "  function compositeSelectionFor(container, metric, row) {",
        coast_delta_anchor,
        coast_delta_insert,
        "quota litoranea nelle card",
    )

    source = base.replace_in_block(
        source,
        "  function enhanceTownPosition() {",
        "  function enhanceIndicatorCards() {",
        "    const metricKey = metricKeyFor(panel);",
        "    const metricKey = metricKeyFor(panel);\n    if (metricKey === 'statisticalCoastlineLength') return;",
        "sidebar litoranea preservata",
    )

    base.VISUAL_GRAMMAR.write_text(source, encoding="utf-8")


def patch_count_layout_css() -> None:
    source = base.CSS.read_text(encoding="utf-8")
    if COUNT_LAYOUT_MARKER in source:
        return
    base.CSS.write_text(source.rstrip() + "\n\n" + COUNT_LAYOUT_CSS.strip() + "\n", encoding="utf-8")


def normalize_territorial_coverage() -> None:
    """Dichiara 7/7 righe rappresentate senza trasformare i tre n.a. in dati."""
    site = base.json.loads(base.SITE_DATA.read_text(encoding="utf-8"))
    metric = site.get("metrics", {}).get("statisticalCoastlineLength")
    if not metric:
        raise RuntimeError("v1.36 refine v2: statisticalCoastlineLength assente.")
    rows = metric.get("rows", [])
    applicable = [row for row in rows if not row.get("notApplicable", False)]
    not_applicable = [row for row in rows if row.get("notApplicable") is True]
    if len(rows) != 7 or len(applicable) != 4 or len(not_applicable) != 3:
        raise RuntimeError("v1.36 refine v2: perimetro linea litoranea inatteso.")
    if any(row.get("value") is not None or row.get("formatted") != "n.a." for row in not_applicable):
        raise RuntimeError("v1.36 refine v2: i Comuni non litoranei devono restare n.a.")
    metric.setdefault("method", {})["coverage"] = (
        "7/7 Comuni rappresentati; 4/4 Comuni litoranei con valore; 3/7 n.a."
    )
    base.SITE_DATA.write_text(base.json.dumps(site, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    base.patch_renderer()
    robust_patch_visual_grammar()
    base.patch_css()
    patch_count_layout_css()
    normalize_territorial_coverage()
    base.validate_final_state()
    print("v1.36 refine v2: lollipop canonici UCS/foreste, costa a quota Versilia, DEGURBA senza sovrapposizioni, 202 metriche.")


if __name__ == "__main__":
    main()
