"""Frozen pharmacy locations and accredited RSA; presence is not care access."""
from a6_pins import Pin as _pin
import math

from semantic_operations import finite
from semantic_query_library_adapters import TOWNS, fingerprint

PHARMACY, RSA = KEYS = ('pharmaciesPer1000', 'accreditedRsaCount')
PHARMACY_FILE = 'data/source-snapshots/a3-health-pharmacies-benchmark-2025.json'
RSA_FILE = 'data/source-snapshots/a3-toscana-rsa-accredited-benchmark-2025.json'
RSA_LOCAL = 'data/source-snapshots/regione-toscana-rsa-accreditate-2025-v140.json'
POPULATION = 'data/source-snapshots/istat-demography-lotto-a-2026-08.json'
DEMO = 'data/source-snapshots/a3-istat-demography-benchmark-2026.json'
PHARMACY_HISTORY = 'data/source-snapshots/salute-farmacie-serie.json'
PHARMACY_YEARS = list(range(2019, 2026))
RSA_HISTORY = 'data/source-snapshots/toscana-rsa-accreditate-serie.json'
RSA_YEARS = list(range(2022, 2026))
PATHS = {PHARMACY: PHARMACY_FILE, RSA: RSA_FILE}
UNITS = {PHARMACY: 'per1000', RSA: 'count'}
URLS = {PHARMACY: 'https://www.dati.salute.gov.it/', RSA: 'https://servizi.toscana.it/RT/RSA/'}
HASHES = {'data/source-snapshots/a3-health-pharmacies-benchmark-2025.json': (_pin('health_facilities#1'), _pin('health_facilities#2')), 'data/source-snapshots/a3-toscana-rsa-accredited-benchmark-2025.json': (_pin('health_facilities#3'), _pin('health_facilities#4')), 'data/source-snapshots/regione-toscana-rsa-accreditate-2025-v140.json': (_pin('health_facilities#5'), _pin('health_facilities#6')), 'data/source-snapshots/istat-demography-lotto-a-2026-08.json': (_pin('health_facilities#7'), _pin('health_facilities#8')), 'data/source-snapshots/a3-istat-demography-benchmark-2026.json': (_pin('health_facilities#9'), _pin('health_facilities#10')), 'data/source-snapshots/salute-farmacie-serie.json': (_pin('health_facilities#11'), _pin('health_facilities#12')), 'data/source-snapshots/toscana-rsa-accreditate-serie.json': (_pin('health_facilities#13'), _pin('health_facilities#14'))}  # Filled from the reviewed, versioned snapshots; never generated at runtime.
NOTES = ['health_facilities_presence_not_access_capacity_quality_or_policy_priority',
         'health_facilities_zero_is_local_presence_not_absence_of_services',
         'health_facilities_no_automatic_relation_to_resident_health_outcomes']


def frozen(engine, path):
    value, ref = engine.file(path)
    if ref.get('path') != path or (ref.get('sha256'), fingerprint(value)) != HASHES[path]:
        raise ValueError('health_facilities_frozen_input_changed')
    return value, ref


def equal(actual, expected):
    if not finite(actual) or not math.isclose(actual, expected, rel_tol=0, abs_tol=1e-9):
        raise ValueError('health_facilities_public_native_mismatch')


def dimensions(key): return ['total']
def scopes(key, dim): return ['tuscany', 'italy'] if key == PHARMACY else []
def operations(key, dim): return ['compare', 'rank'] + (['benchmark_gap'] if key == PHARMACY else [])


def selection_guard(key, dim, op):
    if op in ('series', 'absolute_change', 'relative_change', 'percentage_points', 'trend'):
        raise ValueError('health_facilities_single_snapshot_no_history')
    if op == 'weighted_ratio': raise ValueError('health_facilities_public_rounded_rate_no_reviewed_pooling')
    if op == 'correlation': raise ValueError('health_facilities_pair_not_jointly_reviewed')
    if op == 'anomaly': raise ValueError('health_facilities_peer_anomaly_not_reviewed')
    if op == 'benchmark_gap' and key == RSA:
        raise ValueError('health_facilities_rsa_absolute_regional_stock_not_municipal_rate')


def context(metric, key, dim):
    meta = metric['meta']
    if (dim != 'total' or meta.get('key') != key or meta.get('year') != '2025'
            or meta.get('unit') != UNITS[key] or meta.get('polarity') != 'neutral'
            or metric.get('sourceUrl') != URLS[key]):
        raise ValueError('health_facilities_definition_changed')
    return dict(unit=UNITS[key], population='localized public pharmacy sites, including branches and dispensaries' if key == PHARMACY else 'localized accredited RSA structures, not residents assisted or beds',
                definition='valid unique ministerial site at 31 December 2025 / estimated residents 1 January 2026 × 1000' if key == PHARMACY else 'unique accredited RSA structures present at 31 December 2025',
                method='native site count / native POSAS residents, public round(value,2) retained' if key == PHARMACY else 'native municipal name and facility name deduplication, exact integer count',
                frequency='annual_snapshot', periodBasis='stock 31 December 2025; pharmacy denominator 1 January 2026 explicit',
                nativeComponentsAvailable=False, adapter='health-facilities/'+key+'/v1')


def validated(engine, key):
    metric = engine._catalog['metrics'][key]; context(metric, key, 'total')
    snap, ref = frozen(engine, PATHS[key]); rows = metric['rows']
    if (len(rows) != 7 or {r.get('code') for r in rows} != set(TOWNS)
            or {t['code']: t['name'] for t in engine._catalog['towns']} != TOWNS):
        raise ValueError('health_facilities_municipal_identity_changed')
    if key == PHARMACY:
        demo, _ = frozen(engine, POPULATION); regional, _ = frozen(engine, DEMO)
        populations = {c: next(x['population'] for x in demo['posas']['towns'][n] if x['year'] == 2026) for c,n in TOWNS.items()}
        counts = {c: sum(r[2] == c for r in snap['records']) for c in TOWNS}
        values = {c: round(counts[c]/populations[c]*1000, 2) for c in TOWNS}
        public_pop = engine._catalog['metrics']['population']
        if public_pop['meta']['year'] != '2026': raise ValueError('health_facilities_denominator_period_changed')
        pop_rows = public_pop['rows']
        if len(pop_rows) != 7 or {r.get('code') for r in pop_rows} != set(TOWNS):
            raise ValueError('health_facilities_denominator_identity_changed')
        for row in pop_rows:
            if row['town'] != TOWNS[row['code']]: raise ValueError('health_facilities_denominator_identity_changed')
            equal(row.get('value'), populations[row['code']])
        total = sum(counts.values()) / sum(populations.values()) * 1000
        if metric['method'].get('formula') != 'Sedi con codice ministeriale univoco valide al 31 dicembre 2025 / popolazione residente al 1° gennaio 2026 × 1.000.':
            raise ValueError('health_facilities_formula_changed')
        for scope in ('tuscany','italy'):
            equal(snap['raw'][scope]['population'],regional['benchmarks']['population'][scope])
    else:
        local, _ = frozen(engine, RSA_LOCAL)
        unique = {(r[0],r[2]) for r in snap['records']}
        counts = {c: sum(town.casefold() == n.casefold() for town,_ in unique) for c,n in TOWNS.items()}
        values = counts; populations = None; total = sum(counts.values())
        if len(unique) != snap['benchmarks'][key]['tuscany'] or counts != {c:local['series'][n] for c,n in TOWNS.items()}:
            raise ValueError('health_facilities_rsa_reconciliation_changed')
        if metric['method'].get('formula') != 'Conteggio delle strutture accreditate presenti nel Comune.':
            raise ValueError('health_facilities_formula_changed')
    expected_history = {}
    if key == PHARMACY and any(r.get('series') is not None for r in rows):
        series_snap, _ = frozen(engine, PHARMACY_HISTORY)
        if series_snap.get('years') != PHARMACY_YEARS or {c: v[-1] for c, v in series_snap['counts'].items()} != counts:
            raise ValueError('health_facilities_history_changed')
        residents = {r['code']: dict(zip((int(y) for y in (r.get('series') or {}).get('years') or []), (r.get('series') or {}).get('values') or []))
                     for r in engine._catalog['metrics']['population']['rows']}
        for c in TOWNS:
            if any(y + 1 not in residents[c] for y in PHARMACY_YEARS):
                raise ValueError('health_facilities_history_changed')
            expected_history[c] = dict(years=PHARMACY_YEARS, values=[round(n / residents[c][y + 1] * 1000, 2) for n, y in zip(series_snap['counts'][c], PHARMACY_YEARS)])
    if key == RSA and any((r.get('series') or {}).get('years') not in (None, [2025]) for r in rows):
        # Catalogo costruito: serie degli elenchi regionali al 31/12 (2025 = conteggi pubblicati).
        series_snap, _ = frozen(engine, RSA_HISTORY)
        if series_snap.get('years') != RSA_YEARS or {c: v[-1] for c, v in series_snap['counts'].items()} != counts:
            raise ValueError('health_facilities_history_changed')
        expected_history = {c: dict(years=RSA_YEARS, values=series_snap['counts'][c]) for c in TOWNS}
    for row in rows:
        code = row['code']
        if (row.get('town') != TOWNS[code] or row.get('slug') != '-'.join(TOWNS[code].lower().split())
                or row.get('notApplicable') or row.get('dataUnavailable')):
            raise ValueError('health_facilities_municipal_identity_changed')
        equal(row.get('value'), values[code]); equal(row.get('benchmarkValue'), values[code])
        history = row.get('series')
        # Farmacie: nel catalogo sorgente nessuna serie; nel catalogo costruito esattamente quella ricostruita dallo
        # snapshot rivisto (sedi al 31/12, 2025 = conteggi pubblicati) sui residenti pubblicati al 1° gennaio dell'anno dopo.
        if key == PHARMACY and history is not None and history != expected_history.get(code) or key == RSA and (history != expected_history.get(code, dict(years=[2025],values=[values[code]])) or not all(finite(v) for v in history['values'])):
            raise ValueError('health_facilities_history_changed')
        if row.get('normalized') is not None or row.get('ratioComponents') is not None:
            raise ValueError('health_facilities_unreviewed_components_changed')
    aggregate = metric.get('aggregate') or {}; equal(aggregate.get('value'), total)
    if aggregate.get('label') != ('Densità Versilia' if key == PHARMACY else 'Totale nei 7 Comuni') or metric.get('normalizedAggregate') is not None:
        raise ValueError('health_facilities_aggregate_definition_changed')
    meta = metric['meta'].get('benchmark') or {}; native = snap['benchmarks'][key]
    if meta.get('year') != '2025' or meta.get('sourceSnapshot') != PATHS[key] or meta.get('url') != snap['sourceUrl']:
        raise ValueError('health_facilities_benchmark_definition_changed')
    for scope in ('tuscany','italy'):
        if native[scope] is None:
            if meta.get(scope) is not None: raise ValueError('health_facilities_benchmark_imputed')
        else: equal(meta.get(scope), native[scope])
    return snap, ref, counts, populations


def observation(engine, key, index, dim, period, historical):
    metric = engine._catalog['metrics'][key]; ctx = context(metric,key,dim)
    snap, ref, counts, populations = validated(engine,key); row = metric['rows'][index]; code=row['code']
    if period != '2025': raise ValueError('health_facilities_period_not_frozen')
    evidence = [dict(kind='catalog_snapshot',path=engine.catalog_path,sha256=engine.catalog_hash,valuePointer=f'/metrics/{key}/rows/{index}/value'),
                dict(ref,kind='source_snapshot',recordPointer='/records',recordSelection=dict(municipalityCode=code) if key == PHARMACY else dict(municipalityName=row['town'],deduplicateBy=['municipalityName','facilityName']),nativeCount=counts[code])]
    notes=NOTES[:]
    if key == PHARMACY:
        _, popref = frozen(engine,POPULATION)
        j=next(i for i,r in enumerate(engine.file(POPULATION)[0]['posas']['towns'][row['town']]) if r['year']==2026)
        evidence.append(dict(popref,kind='source_snapshot',recordPointer=f'/posas/towns/{row["town"]}/{j}/population',nativeDenominator=populations[code],denominatorDate='2026-01-01'))
        notes += ['health_pharmacies_public_two_decimals_benchmark_unrounded', 'health_pharmacies_branches_and_seasonal_dispensaries_included', 'health_pharmacies_2025_stock_2026_resident_estimate']
    else: notes += ['health_rsa_accredited_not_contracted_beds_or_residents_assisted','health_rsa_tuscany_336_not_a_comparable_municipal_rate']
    return dict(ctx,metric=key,dimension=dim,geography=code,period=period,value=row['value'],source=snap['sourceUrl'],evidence=evidence,provenance=evidence,notApplicable=False,dataUnavailable=False,missingReason=None), notes


def benchmark(engine,key,scope,municipal):
    if key != PHARMACY or scope not in scopes(key,'total') or municipal['period'] != '2025':
        raise ValueError('health_facilities_benchmark_scope_not_reviewed')
    snap,ref,_,_=validated(engine,key); _,demo_ref=frozen(engine,DEMO)
    evidence=[dict(ref,kind='source_snapshot',recordPointer=f'/benchmarks/{key}/{scope}',nativeComponents=snap['raw'][scope]),dict(demo_ref,kind='source_snapshot',recordPointer=f'/benchmarks/population/{scope}'),dict(kind='catalog_snapshot',path=engine.catalog_path,sha256=engine.catalog_hash,valuePointer=f'/metrics/{key}/meta/benchmark/{scope}')]
    return dict(municipal,geography=scope,value=snap['benchmarks'][key][scope],evidence=evidence,provenance=evidence,benchmarkAggregation='native unique active sites / POSAS estimated residents 1 January 2026; unrounded benchmark, public municipal rounding explicit')
