#!/usr/bin/env python3
"""Materializza i tre indicatori TPL dallo snapshot verificato.

Lo script non interroga la rete e non modifica componenti dell'interfaccia. I
valori derivano esclusivamente dallo snapshot versionato, che conserva URL,
hash e regole della lavorazione GTFS della giornata di servizio di riferimento
(26 agosto 2026 nella v1.19; dal lotto 4 la giornata dello snapshot corrente,
`gtfs_tpl.py`, con il confronto Toscana sugli stessi file).
"""
from __future__ import annotations

import json
import math
import re
from collections import OrderedDict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SITE_PATH = ROOT / "data" / "site-data.json"
REGISTRY_PATH = ROOT / "data" / "source-registry.json"
SNAPSHOT_REF = "data/source-snapshots/mobilita-tpl-2026-08-26.json"
SNAPSHOT_PATH = ROOT / SNAPSHOT_REF
SNAPSHOT_TEMPLATE = "data/source-snapshots/mobilita-tpl-{date}.json"
MONTHS = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
          "novembre", "dicembre")
CATALOG_URL = "https://dati.toscana.it/dataset/rt-oraritb"
BUS_URL = "https://regionetoscana.smartregion.toscana.it/mobility/artifacts/gtfs"
RAIL_URL = (
    "https://dati.toscana.it/dataset/8bb8f8fe-fe7d-41d0-90dc-49f2456180d1/"
    "resource/4f85393b-357d-443d-8378-65de4198505f/download/trenitalia.gtfs"
)
BOUNDARIES_URL = (
    "https://www.istat.it/storage/cartografia/confini_amministrativi/generalizzati/"
    "2026/Limiti01012026_g.zip"
)
SOURCE_URLS = {
    "catalogo": CATALOG_URL,
    "gtfs-autolinee": BUS_URL,
    "gtfs-trenitalia": RAIL_URL,
    "confini-istat": BOUNDARIES_URL,
}
TPL_KEYS = (
    "scheduledTplTripsPer1000",
    "activeTplAccessPoints",
    "tplServiceSpan",
)
SLUGS = {
    "Camaiore": "camaiore",
    "Forte dei Marmi": "forte-dei-marmi",
    "Massarosa": "massarosa",
    "Pietrasanta": "pietrasanta",
    "Seravezza": "seravezza",
    "Stazzema": "stazzema",
    "Viareggio": "viareggio",
}


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=OrderedDict)


def save(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def clock_seconds(value: str) -> int:
    hours, minutes, seconds = (int(part) for part in value.split(":"))
    return hours * 3600 + minutes * 60 + seconds


def date_label(iso: str) -> str:
    year, month, day = (int(part) for part in iso.split("-"))
    return f"{day} {MONTHS[month - 1]} {year}"


def it_int(value: float) -> str:
    return f"{round(value):,}".replace(",", ".")


def it_dec(value: float) -> str:
    return f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def plural_article(value: int) -> str:
    """Articolo plurale davanti a un numero letto in italiano (gli 856, gli 11, i 900)."""
    text = str(value)
    return "gli" if text[0] == "8" or (text.startswith("11") and len(text) in (2, 5)) else "i"


def validate_snapshot(snapshot: dict, towns: list[dict]) -> None:
    reference = str(snapshot.get("referenceDate", ""))
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", reference):
        raise RuntimeError("Data di servizio TPL inattesa")
    if not re.fullmatch(re.escape(reference) + r"-v\d+", str(snapshot.get("snapshotVersion", ""))):
        raise RuntimeError("Versione snapshot TPL inattesa")
    if snapshot.get("status") != "release-verified-7of7" or not snapshot.get("referenceDay"):
        raise RuntimeError("Snapshot TPL non verificato")
    if snapshot.get("scope", {}).get("coverage") != "7/7":
        raise RuntimeError("Copertura TPL diversa da 7/7")

    for source in ("Istat confini 2026", "GTFS Autolinee Toscane", "GTFS Trenitalia"):
        if not re.fullmatch(r"[0-9a-f]{64}", str(snapshot.get("sources", {}).get(source, {}).get("sha256", ""))):
            raise RuntimeError(f"Hash fonte TPL inatteso: {source}")
    tuscany = snapshot.get("tuscany")
    if tuscany is not None:
        if tuscany.get("municipalities") != 273 or not 0 < tuscany.get("served", 0) <= 273:
            raise RuntimeError("Confronto Toscana TPL senza i 273 Comuni")
        for count, mean, rate in (("trips", "tripsMean", "tripsPer1000"), ("accessPoints", "accessPointsMean", "accessPointsPer1000")):
            if (not math.isclose(tuscany[mean], tuscany[count] / 273)
                    or not math.isclose(tuscany[rate], tuscany[count] / tuscany["population"] * 1000)):
                raise RuntimeError(f"Confronto Toscana TPL incoerente: {count}")

    raw = snapshot.get("raw", {})
    expected_towns = {town["name"] for town in towns}
    if set(raw) != expected_towns or len(raw) != 7:
        raise RuntimeError("I Comuni dello snapshot non coincidono con il catalogo")
    for name, item in raw.items():
        if item.get("status") != "ok":
            raise RuntimeError(f"Dato TPL non validato: {name}")
        if item["trips"] != item["busTrips"] + item["railTrips"]:
            raise RuntimeError(f"Ripartizione bus/ferrovia incoerente: {name}")
        span = round((clock_seconds(item["last"]) - clock_seconds(item["first"])) / 3600, 2)
        if not math.isclose(span, item["serviceSpanHours"], abs_tol=1e-12):
            raise RuntimeError(f"Ampiezza oraria incoerente: {name}")
        if not math.isclose(item["tripsPer1000"], item["trips"] / item["population"] * 1000):
            raise RuntimeError(f"Tasso corse incoerente: {name}")
        if not math.isclose(
            item["accessPointsPer1000"], item["activeAccessPoints"] / item["population"] * 1000
        ):
            raise RuntimeError(f"Tasso punti GTFS incoerente: {name}")


def row(town: dict, raw: dict, value_field: str, normalized_field: str | None = None) -> dict:
    item = raw[town["name"]]
    normalized = None
    if normalized_field:
        normalized = {
            "value": item[normalized_field],
            "label": (
                "Corse TPL programmate ogni 1.000 residenti"
                if value_field == "trips"
                else "Punti di accesso GTFS ogni 1.000 residenti"
            ),
            "description": (
                "Corse programmate rapportate alla popolazione residente al 1° gennaio 2026."
                if value_field == "trips"
                else "Punti di accesso GTFS attivi rapportati alla popolazione residente al 1° gennaio 2026."
            ),
            "unit": "per1000",
        }
    return {
        "town": town["name"],
        "code": town["code"],
        "slug": SLUGS[town["name"]],
        "value": item[value_field],
        "formatted": None,
        "series": None,
        "normalized": normalized,
        "benchmarkValue": item[value_field],
    }


def metric_meta(key: str, label: str, description: str, unit: str, search_terms: list[str], year: str) -> dict:
    return {
        "key": key,
        "theme": "mobilita",
        "label": label,
        "shortLabel": label,
        "description": description,
        "unit": unit,
        "year": year,
        "source": "Regione Toscana — GTFS Autolinee Toscane e Trenitalia",
        "polarity": "neutral",
        "detailGroup": "tpl",
        "searchTerms": search_terms,
    }


def build_metrics(site: dict, snapshot: dict) -> OrderedDict[str, dict]:
    towns = site["towns"]
    raw = snapshot["raw"]
    total_population = sum(raw[town["name"]]["population"] for town in towns)
    label = date_label(snapshot["referenceDate"])
    snapshot_ref = SNAPSHOT_TEMPLATE.format(date=snapshot["referenceDate"])

    trip_values = [raw[town["name"]]["trips"] for town in towns]
    point_values = [raw[town["name"]]["activeAccessPoints"] for town in towns]
    span_values = [raw[town["name"]]["serviceSpanHours"] for town in towns]
    trip_total = sum(trip_values)
    point_total = sum(point_values)
    span_total = sum(span_values)

    trip_meta = metric_meta(
        TPL_KEYS[0],
        "Corse TPL programmate",
        "Corse di autobus e ferrovia programmate nel giorno di riferimento che servono almeno un punto di accesso utilizzabile dai passeggeri nel Comune. Nel confronto puoi passare dal valore assoluto alle corse ogni 1.000 residenti.",
        "number",
        ["tpl", "trasporto pubblico", "autobus", "bus", "treno", "ferrovia", "corse", "partenze"],
        label,
    )
    trip_meta["normalized"] = {
        "label": "Corse TPL programmate ogni 1.000 residenti",
        "description": "Corse programmate rapportate alla popolazione residente: consente un confronto meno dipendente dalla dimensione demografica dei Comuni.",
        "unit": "per1000",
    }
    points_meta = metric_meta(
        TPL_KEYS[1],
        "Punti di accesso GTFS attivi",
        "Punti di accesso presenti nei GTFS ufficiali e serviti nel giorno di riferimento. Ogni punto è identificato dalla coppia feed e stop_id; nel confronto puoi leggere sia il conteggio sia i punti ogni 1.000 residenti.",
        "number",
        ["tpl", "fermate", "stop", "gtfs", "accesso", "autobus", "treno"],
        label,
    )
    points_meta["shortLabel"] = "Punti di accesso TPL"
    points_meta["normalized"] = {
        "label": "Punti di accesso GTFS ogni 1.000 residenti",
        "description": "Punti GTFS attivi rapportati ai residenti. È una densità dell'offerta dati, non la distanza pedonale della popolazione dalle fermate.",
        "unit": "per1000",
    }
    span_meta = metric_meta(
        TPL_KEYS[2],
        "Ampiezza oraria programmata del servizio TPL",
        "Intervallo, calcolato sui secondi GTFS, tra la prima e l'ultima partenza programmata che serve il Comune nella giornata operativa di riferimento.",
        "hours",
        ["tpl", "orario", "prima corsa", "ultima corsa", "ampiezza", "servizio", "bus", "treno"],
        label,
    )
    span_meta["shortLabel"] = "Ampiezza oraria TPL"

    metrics = OrderedDict()
    metrics[TPL_KEYS[0]] = {
        "meta": trip_meta,
        "sourceUrl": CATALOG_URL,
        "sourceUrls": SOURCE_URLS,
        "rows": [row(town, raw, "trips", "tripsPer1000") for town in towns],
        "aggregate": {
            "value": trip_total / 7,
            "label": "Media dei 7 Comuni",
            "note": "Media aritmetica dei sette conteggi comunali. Il totale territoriale non è usato come benchmark perché una stessa corsa può servire più Comuni.",
            "formatted": it_int(trip_total / 7),
            "totalValue": trip_total,
            "totalFormatted": it_int(trip_total),
        },
        "normalizedAggregate": {
            "value": trip_total / total_population * 1000,
            "label": "Media ponderata dei 7 Comuni",
            "note": "Rapporto tra la somma dei conteggi comunali e la popolazione complessiva dei sette Comuni.",
            "formatted": it_dec(trip_total / total_population * 1000),
        },
        "method": {
            "type": "Elaborazione GTFS Osservatorio Versilia",
            "formula": f"Per il {label} si selezionano i service_id attivi da calendar e calendar_dates. Una trip_id è contata una sola volta per Comune se serve almeno uno stop_id geolocalizzato nel territorio comunale in cui sia consentita salita o discesa; il dettaglio separa autobus e ferrovia.",
            "caveat": f"Fotografia del servizio programmato di un {snapshot['referenceDay']}: non misura corse effettivamente svolte, puntualità, capacità o passeggeri. Una stessa corsa può servire più Comuni.",
            "coverage": "7/7",
            "snapshot": snapshot_ref,
        },
    }
    metrics[TPL_KEYS[1]] = {
        "meta": points_meta,
        "sourceUrl": CATALOG_URL,
        "sourceUrls": SOURCE_URLS,
        "rows": [row(town, raw, "activeAccessPoints", "accessPointsPer1000") for town in towns],
        "aggregate": {
            "value": point_total / 7,
            "label": "Media dei 7 Comuni",
            "note": "Media aritmetica dei sette conteggi comunali di punti di accesso GTFS attivi. Il totale territoriale resta descrittivo e non è il riferimento del lollipop.",
            "formatted": it_int(point_total / 7),
            "totalValue": point_total,
            "totalFormatted": it_int(point_total),
        },
        "normalizedAggregate": {
            "value": point_total / total_population * 1000,
            "label": "Media ponderata dei 7 Comuni",
            "note": f"Rapporto tra {plural_article(point_total)} {it_int(point_total)} punti di accesso GTFS comunali e la popolazione complessiva.",
            "formatted": it_dec(point_total / total_population * 1000),
        },
        "method": {
            "type": "Elaborazione GTFS Osservatorio Versilia",
            "formula": f"Si contano le coppie (feed, stop_id) attive il {label}, utilizzabili dai passeggeri e attribuite al Comune tramite coordinate e confini Istat 2026; gli identificativi dei due feed non vengono fusi.",
            "caveat": "Un punto GTFS è un punto di accesso dati: direzioni, banchine o feed differenti possono rappresentare separatamente luoghi fisicamente molto vicini. Non misura la copertura pedonale entro 500 metri.",
            "coverage": "7/7",
            "snapshot": snapshot_ref,
        },
    }
    metrics[TPL_KEYS[2]] = {
        "meta": span_meta,
        "sourceUrl": CATALOG_URL,
        "sourceUrls": SOURCE_URLS,
        "rows": [row(town, raw, "serviceSpanHours") for town in towns],
        "aggregate": {
            "value": span_total / 7,
            "label": "Media dei 7 Comuni",
            "note": "Media aritmetica delle sette ampiezze orarie comunali; la somma delle ore comunali non è un benchmark interpretabile.",
            "formatted": f"{it_dec(span_total / 7)} h",
            "totalValue": span_total,
            "totalFormatted": f"{it_dec(span_total)} h",
        },
        "normalizedAggregate": None,
        "method": {
            "type": "Elaborazione GTFS Osservatorio Versilia",
            "formula": f"Differenza in ore, calcolata sui secondi GTFS, tra la prima e l'ultima partenza programmata che serve almeno un punto di accesso del Comune il {label}. Gli orari oltre 24:00 restano nella stessa giornata operativa.",
            "caveat": "Misura l'estensione temporale dell'offerta, non la frequenza: una singola corsa molto presto o molto tardi può ampliare la finestra senza implicare un servizio frequente durante tutta la giornata.",
            "coverage": "7/7",
            "snapshot": snapshot_ref,
        },
    }
    tuscany = snapshot.get("tuscany")
    if tuscany is not None:
        common = {
            "year": label, "italy": None, "sourceSnapshot": snapshot_ref, "url": CATALOG_URL,
            "source": "Regione Toscana — GTFS Autolinee Toscane e Trenitalia, stessi file e stessa giornata dei Comuni",
        }
        scope = (f"Tutti i 273 Comuni toscani, attribuiti con le stesse coordinate GTFS e gli stessi confini Istat 2026, nella "
                 f"giornata di servizio del {label}.")
        metrics[TPL_KEYS[0]]["meta"]["benchmark"] = dict(
            common, tuscany=tuscany["tripsMean"], normalized={"tuscany": tuscany["tripsPer1000"], "italy": None},
            note=(f"{scope} Valore assoluto: media dei conteggi comunali (0 per un Comune senza corse), come la media dei 7 Comuni. "
                  f"Ogni 1.000 residenti: {it_int(tuscany['trips'])} corse comunali / {it_int(tuscany['population'])} residenti al "
                  "1° gennaio 2026, come la media ponderata dei 7 Comuni. Il GTFS è regionale: nessun confronto Italia con le stesse regole."))
        metrics[TPL_KEYS[1]]["meta"]["benchmark"] = dict(
            common, tuscany=tuscany["accessPointsMean"], normalized={"tuscany": tuscany["accessPointsPer1000"], "italy": None},
            note=(f"{scope} Valore assoluto: media dei punti di accesso comunali (0 per un Comune senza servizio), come la media dei 7 "
                  f"Comuni. Ogni 1.000 residenti: {it_int(tuscany['accessPoints'])} punti / {it_int(tuscany['population'])} residenti al "
                  "1° gennaio 2026. Il GTFS è regionale: nessun confronto Italia con le stesse regole."))
        metrics[TPL_KEYS[2]]["meta"]["benchmark"] = dict(
            common, tuscany=tuscany["serviceSpanMean"],
            note=(f"{scope} Media delle ampiezze orarie dei {tuscany['served']} Comuni toscani con almeno una partenza nella giornata, "
                  "come la media dei 7 Comuni. Il GTFS è regionale: nessun confronto Italia con le stesse regole."))
    return metrics


def apply_site(site: dict, snapshot: dict) -> None:
    validate_snapshot(snapshot, site["towns"])
    tpl_metrics = build_metrics(site, snapshot)
    old_metrics = site["metrics"]
    rebuilt = OrderedDict()
    inserted = False
    for key, metric in old_metrics.items():
        if key in TPL_KEYS:
            continue
        rebuilt[key] = metric
        if key == "inboundCommutersRate":
            rebuilt.update(tpl_metrics)
            inserted = True
    if not inserted:
        raise RuntimeError("Ancora mobilità non trovata nel catalogo")
    site["metrics"] = rebuilt

    theme = site["themes"]["mobilita"]
    theme["description"] = "Pendolarismo, trasporto pubblico, parco veicolare, ricarica elettrica, connettività digitale e mobilità lenta."
    sections = [section for section in theme["sections"] if section.get("key") != "trasporto-pubblico"]
    section = {
        "key": "trasporto-pubblico",
        "label": "Trasporto pubblico",
        "description": "Offerta programmata di autobus e ferrovia: corse, punti di accesso e ampiezza della giornata di servizio sui GTFS ufficiali regionali.",
        "metrics": list(TPL_KEYS),
    }
    index = next((i + 1 for i, item in enumerate(sections) if item.get("key") == "pendolarismo"), None)
    if index is None:
        raise RuntimeError("Sezione pendolarismo non trovata")
    sections.insert(index, section)
    theme["sections"] = sections
    theme["metrics"] = [key for item in sections for key in item["metrics"]]

    for town in site["towns"]:
        item = snapshot["raw"][town["name"]]
        site["details"][town["code"]]["mobility"]["tpl"] = {
            "referenceDate": date_label(snapshot["referenceDate"]),
            "trips": item["trips"],
            "busTrips": item["busTrips"],
            "railTrips": item["railTrips"],
            "activeAccessPoints": item["activeAccessPoints"],
            "routes": item["routes"],
            "firstDeparture": item["firstDisplay"],
            "lastDeparture": item["lastDisplay"],
            "serviceSpanHours": item["serviceSpanHours"],
        }


def apply_snapshot(site: dict, snapshot: dict) -> None:
    """Aggiorna in place i tre indicatori e il dettaglio comunale (snapshot di una nuova giornata di servizio)."""
    validate_snapshot(snapshot, site["towns"])
    for key, metric in build_metrics(site, snapshot).items():
        if key not in site["metrics"]:
            raise RuntimeError(f"Indicatore TPL assente dal catalogo: {key}")
        site["metrics"][key] = metric
    for town in site["towns"]:
        item = snapshot["raw"][town["name"]]
        site["details"][town["code"]]["mobility"]["tpl"] = {
            "referenceDate": date_label(snapshot["referenceDate"]),
            "trips": item["trips"],
            "busTrips": item["busTrips"],
            "railTrips": item["railTrips"],
            "activeAccessPoints": item["activeAccessPoints"],
            "routes": item["routes"],
            "firstDeparture": item["firstDisplay"],
            "lastDeparture": item["lastDisplay"],
            "serviceSpanHours": item["serviceSpanHours"],
        }


def apply_registry(registry: dict) -> None:
    profile_id = "regione-toscana-gtfs-scheduled"
    registry["sourceProfiles"][profile_id] = {
        "publisher": "Regione Toscana",
        "frequency": "continuous",
        "frequencyLabel": "Aggiornamento continuo del feed programmato",
        "expectedRelease": "Feed mobile; la data di servizio viene congelata tramite snapshot e hash delle fonti",
        "acquisitionMethod": "Download dei GTFS ufficiali Autolinee Toscane e Trenitalia; selezione del calendario della data di riferimento; join spaziale dei punti di accesso ai confini comunali Istat 2026; conteggi senza stime.",
        "licenseName": "CC BY",
        "licenseUrl": CATALOG_URL,
    }
    for url in SOURCE_URLS.values():
        registry["sourceProfileByUrl"][url] = profile_id
        registry.setdefault("sourceUrlProfiles", {})[url] = profile_id
    for key in TPL_KEYS:
        registry["metricOverrides"][key] = {"profile": profile_id}
    registry["expectedMetricCount"] = 149
    registry["expectedInlineMetricCount"] = 145
    registry["expectedExternalMetricCount"] = 4


def main() -> None:
    site = load(SITE_PATH)
    registry = load(REGISTRY_PATH)
    snapshot = load(SNAPSHOT_PATH)
    apply_site(site, snapshot)
    apply_registry(registry)
    save(SITE_PATH, site)
    save(REGISTRY_PATH, registry)
    print("TPL v1.19.0 materializzato: 3 indicatori, 7/7 Comuni, 856 punti GTFS verificati.")


if __name__ == "__main__":
    main()
