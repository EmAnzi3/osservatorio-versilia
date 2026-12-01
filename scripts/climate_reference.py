#!/usr/bin/env python3
"""Clima: riferimento di contesto Toscana/Italia per l'anomalia 2025 rispetto al 1991–2020 (decisione di Ema, 1 dicembre 2026).

Non è un confronto omogeneo: Toscana (Consorzio LaMMA, rapporto «dati climatici 2025») e Italia (ISPRA, indicatori
ambientali e Rapporto SNPA sul clima 2025) sono calcolate dalle reti di stazioni con metodi propri; la Versilia è la media
semplice delle anomalie dei sette Comuni sulle serie pubblicate dal sito (LaMMA + Copernicus ERA5-Land). Per questo il
valore entra nel catalogo come `meta.contextBenchmark`, non come `meta.benchmark`, e la pagina lo mostra separato con la
dicitura «metodo diverso». Si legge solo ciò che le fonti scrivono: nessun valore è ricalcolato.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html
import re
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
BENCHMARK = "data/source-snapshots/clima-riferimento-2025.json"
METRICS = ("climateTemperatureTrend50y", "climatePrecipitationTrend50y", "climateTminTrend", "climateTmaxTrend")
YEAR, NORMAL = 2025, (1991, 2020)
TOWNS = 7

ISPRA_T = "https://indicatoriambientali.isprambiente.it/it/clima/temperatura-media"
ISPRA_CLIMA = "https://indicatoriambientali.isprambiente.it/it/clima"
SNPA = "https://www.snpambiente.it/wp-content/uploads/2026/07/Rapporto-SNPA-clima-2025.pdf"
LAMMA = "https://www.lamma.toscana.it/sites/default/files/doc/meteo/report/Lamma_report_2025.pdf"
LAMMA_NEWS = ("https://www.lamma.toscana.it/news/il-clima-toscana-nel-2025-tra-record-di-caldo-e-piogge-eccezionali-"
              "presentato-il-rapporto")

NUM = r"([+-]?\d+(?:[.,]\d+)?)"
PATTERNS = {
    # ISPRA, scheda «Temperatura media»: anomalia nazionale 2025.
    ("italy", "temperature"): (ISPRA_T, rf"Nel 2025 l.anomalia, rispetto alla media climatologica 1991-2020, della temperatura media in Italia \({NUM} ?°C\)"),
    # ISPRA, pagina «Clima»: precipitazione cumulata 2025 rispetto al 1991–2020.
    ("italy", "precipitation"): (ISPRA_CLIMA, rf"Nel 2025 le precipitazioni cumulate annuali in Italia sono state [^.()]*?1991-2020 \({NUM}%\)"),
    # Rapporto SNPA 2025, capitolo temperature: anomalie nazionali di massime e minime.
    ("italy", "tmax"): (SNPA, rf"Il 2025 si colloca al quarto posto della serie anche per l.anomalia della temperatura massima \({NUM} ?°C\)"),
    ("italy", "tmin"): (SNPA, rf"anomalia della temperatura massima \([^)]*\) e al terzo posto per l.anomalia di temperatura minima \({NUM} ?°C\)"),
    # LaMMA, rapporto 2025: anomalie regionali.
    ("tuscany", "temperature"): (LAMMA, rf"Il 2025 è risultato in Toscana il quarto anno più caldo a partire dal 1955\. L.anomalia di temperatura media, rispetto al periodo 1991- ?2020, è stata di {NUM} ?°C"),
    ("tuscany", "tmin"): (LAMMA, rf"Stesso andamento per l.anomalia delle temperature minime \({NUM} ?°C\)"),
    ("tuscany", "tmax"): (LAMMA, rf"Stesso andamento per l.anomalia delle temperature minime \([^)]*\) e delle massime \({NUM} ?°C\)"),
    ("tuscany", "precipitation"): (LAMMA, rf"2025: piogge sopra media {NUM}% totale Toscana"),
}
# Intervalli di plausibilità: un valore fuori intervallo indica una lettura sbagliata, non un anno estremo.
RANGE = {"temperature": (-3.0, 4.0), "tmin": (-3.0, 4.0), "tmax": (-3.0, 4.0), "precipitation": (-80.0, 150.0)}
KEY = {"climateTemperatureTrend50y": "temperature", "climatePrecipitationTrend50y": "precipitation",
       "climateTminTrend": "tmin", "climateTmaxTrend": "tmax"}
MEASURE = {"temperature": "Anomalia della temperatura media nel 2025", "precipitation": "Scarto delle precipitazioni nel 2025",
           "tmin": "Anomalia delle temperature minime nel 2025", "tmax": "Anomalia delle temperature massime nel 2025"}
SOURCE = {
    ("tuscany", "temperature"): ("Consorzio LaMMA, «dati climatici 2025»", LAMMA),
    ("tuscany", "precipitation"): ("Consorzio LaMMA, «dati climatici 2025»", LAMMA),
    ("tuscany", "tmin"): ("Consorzio LaMMA, «dati climatici 2025»", LAMMA),
    ("tuscany", "tmax"): ("Consorzio LaMMA, «dati climatici 2025»", LAMMA),
    ("italy", "temperature"): ("ISPRA, indicatori ambientali · Temperatura media", ISPRA_T),
    ("italy", "precipitation"): ("ISPRA, indicatori ambientali · Precipitazione cumulata", ISPRA_CLIMA),
    ("italy", "tmin"): ("Rapporto SNPA «Il clima in Italia nel 2025»", SNPA),
    ("italy", "tmax"): ("Rapporto SNPA «Il clima in Italia nel 2025»", SNPA),
}


class ClimateReferenceError(RuntimeError):
    pass


def flat(text: str) -> str:
    """Testo su una riga: tag rimossi, entità sciolte, spazi (anche a capo e non separabili) ridotti a uno."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\s+", " ", text.replace("’", "'")).strip()


def number(raw: str) -> float:
    return float(raw.replace(",", "."))


def read(texts: dict[str, str]) -> dict[tuple[str, str], float]:
    """Un valore per coppia (territorio, grandezza); se la frase compare più volte, tutte le occorrenze devono coincidere."""
    out = {}
    for pair, (url, pattern) in PATTERNS.items():
        found = {number(m) for m in re.findall(pattern, texts[url])}
        if len(found) != 1:
            raise ClimateReferenceError(f"{pair[0]} {pair[1]}: {len(found)} valori distinti in {url}")
        value = found.pop()
        low, high = RANGE[pair[1]]
        if not low <= value <= high:
            raise ClimateReferenceError(f"{pair[0]} {pair[1]}: {value} fuori intervallo")
        out[pair] = value
    return out


def build_snapshot(fetch: Callable[[str], bytes], pdf_pages: Callable[[bytes], list[str]]) -> dict[str, Any]:
    raw = {url: fetch(url) for url in sorted({url for url, _ in PATTERNS.values()})}
    texts = {url: flat(" ".join(pdf_pages(data)) if data[:5] == b"%PDF-" else data.decode("utf-8", "replace"))
             for url, data in raw.items()}
    values = read(texts)
    indicators = {}
    for key, name in KEY.items():
        indicators[key] = {"measure": MEASURE[name], "unit": "percent" if name == "precipitation" else "celsius"}
        for area in ("tuscany", "italy"):
            label, url = SOURCE[(area, name)]
            indicators[key][area] = {"value": values[(area, name)], "source": label, "url": url}
    return {
        "schemaVersion": 1, "year": YEAR, "normal": f"{NORMAL[0]}–{NORMAL[1]}", "indicators": indicators,
        "sources": {url: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)} for url, data in raw.items()},
        "context": {"lammaNews": LAMMA_NEWS},
        "rule": "Valori letti come scritti dalle fonti; nessun ricalcolo. Toscana e Italia usano reti di stazioni e metodi propri.",
        "qualityGate": {"status": "PASS", "checks": ["8/8 valori letti, ciascuno univoco nella fonte", "valori entro gli intervalli di plausibilità"]},
        "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def versilia(payload: dict[str, Any], series_key: str, percent: bool) -> float:
    """Media semplice delle anomalie comunali 2025 rispetto alla media 1991–2020 della stessa serie."""
    towns = payload["municipalities"]
    if len(towns) != TOWNS:
        raise ClimateReferenceError(f"{len(towns)} Comuni nella serie, attesi {TOWNS}")
    anomalies = []
    for town, s in towns.items():
        by_year = {int(y): v for y, v in zip(s["years"], s[series_key])}
        normal = [by_year.get(y) for y in range(NORMAL[0], NORMAL[1] + 1)]
        if any(not isinstance(v, (int, float)) for v in normal) or not isinstance(by_year.get(YEAR), (int, float)):
            raise ClimateReferenceError(f"{town}: serie {series_key} incompleta tra {NORMAL[0]} e {YEAR}")
        mean = sum(normal) / len(normal)
        anomalies.append((by_year[YEAR] / mean - 1) * 100 if percent else by_year[YEAR] - mean)
    return sum(anomalies) / len(anomalies)


def apply_benchmark(key: str, metric: dict[str, Any], snap: dict[str, Any], path: str, root: Path = ROOT) -> None:
    import json

    storage = metric["dataStorage"]
    if storage.get("seriesKey") != KEY[key]:
        raise ClimateReferenceError(f"{key}: seriesKey {storage.get('seriesKey')} inattesa")
    item = snap["indicators"][key]
    percent = item["unit"] == "percent"
    payload = json.loads((root / storage["path"]).read_text(encoding="utf-8"))
    # LaMMA scrive lo scarto delle piogge «rispetto alla media» senza indicare il trentennio: non lo si attribuisce.
    unit_note = ("scarto percentuale dalla media del periodo (1991–2020 per Versilia e Italia; LaMMA indica «rispetto alla "
                 "media»)" if percent else f"differenza in °C dalla media {snap['normal']}")
    metric["meta"]["contextBenchmark"] = {
        "year": str(snap["year"]), "normal": snap["normal"], "measure": item["measure"], "unit": item["unit"],
        "versilia": {"value": versilia(payload, storage["seriesKey"], percent),
                     "source": "Media semplice dei 7 comuni sulle serie del sito"},
        "tuscany": item["tuscany"], "italy": item["italy"], "sourceSnapshot": path,
        "note": (f"Riferimento di contesto, non confronto omogeneo: {unit_note}. Toscana (LaMMA) e Italia "
                 "(ISPRA/SNPA) sono calcolate dalle reti di stazioni con metodi propri; la Versilia dalla ricostruzione "
                 "territoriale del sito (LaMMA + Copernicus ERA5-Land). Gli ordini di grandezza sono confrontabili, le "
                 "differenze di pochi decimi no."),
    }
