"""Municipal real estate by declared use (MEF census of public real estate): share of assets owned by the municipality."""
from a6_pins import Pin as _pin
import math
import re

from materialize_municipal_property import KEY, ORDER, build_metric
from semantic_operations import finite
from semantic_query_library_adapters import TOWNS, fingerprint

KEYS = (KEY,)
PATH_RE = re.compile(r'data/source-snapshots/mef-immobili-comunali-(20[0-9]{2})[.]json')
HASH = _pin('municipal_property#1')
FINGERPRINT = _pin('municipal_property#2')
DIMENSIONS = [f'part:{k}' for k in ORDER]
NOTES = ['municipal_property_declared_use_not_audited',
         'municipal_property_uneven_compilation_between_municipalities',
         'municipal_property_buildings_and_land_counted_alike',
         'municipal_property_unused_is_not_waste_or_abandonment',
         'municipal_property_single_vintage_no_time_comparison']


def frozen_path(engine, key):
    path = engine._catalog['metrics'][key]['meta'].get('sourceMeta', {}).get('snapshot')
    if not PATH_RE.fullmatch(str(path)):
        raise ValueError('municipal_property_frozen_input_changed')
    return path


def dimensions(key): return list(DIMENSIONS)
def scopes(key, dim): return ['tuscany', 'italy']
def operations(key, dim): return ['compare', 'rank', 'benchmark_gap']


def selection_guard(key, dim, op):
    if op in ('absolute_change', 'relative_change', 'percentage_points', 'trend', 'series'):
        raise ValueError('municipal_property_single_vintage_no_time_comparison')
    if op == 'weighted_ratio': raise ValueError('municipal_property_pooling_not_reviewed')
    if op == 'correlation': raise ValueError('municipal_property_pair_not_jointly_reviewed')
    if op == 'anomaly': raise ValueError('municipal_property_peer_anomaly_not_reviewed')


def context(metric, key, dim):
    meta = metric['meta']
    if (key not in KEYS or dim not in DIMENSIONS or meta.get('key') != key or meta.get('unit') != 'percent'
            or meta.get('compositeType') != 'distribution' or meta.get('theme') != 'bilanci'):
        raise ValueError('municipal_property_definition_changed')
    return dict(unit='percent', population='real estate assets owned by the municipality (MEF census, one asset per row)',
                definition=f'assets with declared use «{dim[5:]}» / assets owned × 100',
                method='counts from the MEF census; Versilia, Tuscany and Italy on summed counts',
                frequency='annual_vintage', periodBasis='MEF census survey year',
                nativeComponentsAvailable=True, adapter='municipal-property/'+dim+'/v1')


def validated(engine, key):
    path = frozen_path(engine, key)
    snap, ref = engine.file(path)
    if ref.get('path') != path or ref.get('sha256') != HASH or fingerprint(snap) != FINGERPRINT:
        raise ValueError('municipal_property_frozen_input_changed')
    if {t['code']: t['name'] for t in engine._catalog['towns']} != TOWNS:
        raise ValueError('municipal_property_municipal_identity_changed')
    if snap.get('qualityGate', {}).get('status') != 'PASS' or set(snap.get('towns', {})) != set(TOWNS):
        raise ValueError('municipal_property_quality_gate_missing')
    rebuilt = build_metric(snap, engine._catalog['metrics']['population']['rows'], path)
    if fingerprint(engine._catalog['metrics'][key]) != fingerprint(rebuilt):
        raise ValueError('municipal_property_catalog_native_reconciliation_changed')
    return snap, ref


def available_periods(engine, key, dim, row):
    snap, _ = validated(engine, key)
    return [str(snap['year'])]


def observation(engine, key, index, dim, period, historical):
    metric = engine._catalog['metrics'][key]; ctx = context(metric, key, dim)
    snap, ref = validated(engine, key)
    if period != str(snap['year']): raise ValueError('municipal_property_period_not_frozen')
    row = metric['rows'][index]; code = row['code']; t = snap['towns'][code]; state = dim[5:]
    part = next(p for p in row['parts'] if p['key'] == state)
    value = t['states'][state] / t['owned'] * 100
    if not finite(part['value']) or not math.isclose(part['value'], value, rel_tol=0, abs_tol=1e-9):
        raise ValueError('municipal_property_public_native_mismatch')
    native = dict(assets=t['states'][state], owned=t['owned'], buildings=t['buildings'], land=t['land'], contractsWithThirdParties=t['contracts'])
    evidence = [dict(kind='catalog_snapshot', path=engine.catalog_path, sha256=engine.catalog_hash,
                     valuePointer=f'/metrics/{key}/rows/{index}/parts/{ORDER.index(state)}/value'),
                dict(ref, kind='source_snapshot', recordPointer=f'/towns/{code}', nativeComponents=native)]
    result = dict(ctx, metric=key, dimension=dim, geography=code, period=period, value=value, source=snap['pages']['immobili'],
                  evidence=evidence, provenance=evidence, notApplicable=False, dataUnavailable=False, missingReason=None)
    return result, list(NOTES)


def benchmark(engine, key, scope, municipal):
    snap, ref = validated(engine, key)
    dim = municipal['dimension']
    if key not in KEYS or scope not in scopes(key, dim) or municipal['period'] != str(snap['year']) or dim not in DIMENSIONS:
        raise ValueError('municipal_property_benchmark_scope_not_reviewed')
    s = snap['scopes'][scope]; state = dim[5:]
    value = s['states'][state] / s['owned'] * 100
    published = engine._catalog['metrics'][key]['meta']['benchmark']['parts'][scope][ORDER.index(state)]
    if not math.isclose(published, s['statesPct'][state], rel_tol=0, abs_tol=1e-6):
        raise ValueError('municipal_property_public_native_mismatch')
    evidence = [dict(ref, kind='source_snapshot', recordPointer=f'/scopes/{scope}', nativeComponents=dict(assets=s['states'][state], owned=s['owned'], municipalities=s['municipalities'])),
                dict(kind='catalog_snapshot', path=engine.catalog_path, sha256=engine.catalog_hash,
                     valuePointer=f'/metrics/{key}/meta/benchmark/parts/{scope}/{ORDER.index(state)}')]
    return dict(municipal, geography=scope, value=value, evidence=evidence, provenance=evidence,
                benchmarkAggregation='sum of assets with the declared use / sum of assets owned, all municipalities of the scope')
