#!/usr/bin/env python3
"""Serie e confronto Toscana/Italia delle sedi scolastiche statali (anagrafe MIM, a.s. 2015/16–2026/27).

Stessa regola del valore pubblicato (`mim-school-sites-{anno}.json`, `update_source_data.mim_school_counts`):
codici scuola univoci dell'anagrafe delle scuole statali; Comune da REGIONE=TOSCANA, PROVINCIA=LUCCA e
DESCRIZIONECOMUNE; paritarie escluse. Un file per anno scolastico nel catalogo MIM (nomi dei file degli anni
2015/16–2024/25 già verificati nella serie degli alunni, `mim-alunni-serie.json`).
Confronto: sedi ogni 1.000 residenti al 1° gennaio dell'anno di inizio, per la Toscana e per l'Italia. L'anagrafe
statale MIM non comprende le scuole delle Province autonome di Trento e Bolzano e della Valle d'Aosta: per l'Italia
il denominatore esclude i residenti di quelle regioni (copertura dichiarata sui residenti).
Controlli: l'anno pubblicato coincide con i conteggi pubblicati dei 7 Comuni, della Toscana e dell'Italia.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import re
from typing import Any, Callable

LEAF = "https://dati.istruzione.it/opendata/opendata/catalogo/elements1/"
SNAPSHOT = "data/source-snapshots/mim-sedi-scolastiche-serie.json"
BENCHMARK = "data/source-snapshots/mim-sedi-scolastiche-benchmark-{year}.json"
PUBLISHED = "data/source-snapshots/mim-school-sites-{year}.json"
STUDENTS = "data/source-snapshots/mim-alunni-serie.json"
METRIC = "schoolSites"
METRICS = (METRIC,)
FIRST = 2015
NOT_IN_REGISTRY = ("TRENTINO-ALTO ADIGE", "VALLE D'AOSTA")
EXCLUDED_PROVINCES = {"007", "021", "022"}  # Valle d'Aosta, Bolzano, Trento (codici Istat di provincia)
TUSCANY = {"045", "046", "047", "048", "049", "050", "051", "052", "053", "100"}


class SchoolSitesError(RuntimeError):
    pass


def tag(year: int) -> str:
    return f"{year}{(year + 1) % 100:02d}"


def school_year(year: int) -> str:
    return f"{year}/{(year + 1) % 100:02d}"


def read(body: bytes, year: int) -> dict[str, tuple[str, str, str]]:
    """Codice scuola → (regione, provincia, comune), con gli stessi controlli dell'aggiornatore corrente."""
    text = body.decode("utf-8-sig")
    if "<html" in text[:500].lower():
        raise SchoolSitesError(f"{school_year(year)}: risposta HTML invece del CSV")
    first = text.split("\n", 1)[0]
    reader = csv.DictReader(io.StringIO(text), delimiter=";" if first.count(";") > first.count(",") else ",")
    need = {"ANNOSCOLASTICO", "REGIONE", "PROVINCIA", "CODICESCUOLA", "DESCRIZIONECOMUNE"}
    if not need.issubset(reader.fieldnames or []):
        raise SchoolSitesError(f"{school_year(year)}: intestazioni MIM attese mancanti")
    codes: dict[str, tuple[str, str, str]] = {}
    for row in reader:
        if row["ANNOSCOLASTICO"].strip() != tag(year):
            raise SchoolSitesError(f"{school_year(year)}: riga di un altro anno scolastico ({row['ANNOSCOLASTICO']})")
        code = row["CODICESCUOLA"].strip()
        info = (row["REGIONE"].strip().upper(), row["PROVINCIA"].strip().upper(), row["DESCRIZIONECOMUNE"].strip().upper())
        if not code or codes.get(code, info) != info:
            raise SchoolSitesError(f"{school_year(year)}: codice scuola vuoto o con attributi diversi ({code})")
        codes[code] = info
    return codes


def counts(codes: dict[str, tuple[str, str, str]], towns: dict[str, str]) -> dict[str, Any]:
    municipal = {}
    for istat, name in towns.items():
        found = sum(1 for region, province, town in codes.values() if region == "TOSCANA" and province == "LUCCA" and town == name)
        if not found:
            raise SchoolSitesError(f"nessuna sede per {name}")
        municipal[istat] = found
    regions: dict[str, int] = {}
    for region, _, _ in codes.values():
        regions[region] = regions.get(region, 0) + 1
    return {"municipal": municipal, "tuscany": regions.get("TOSCANA", 0), "italy": len(codes), "regions": dict(sorted(regions.items()))}


def registry_names(students: dict[str, Any], catalog: bytes, last: int) -> dict[int, str]:
    names = {}
    for label, files in students["archives"].items():
        names[int(label[:4])] = files["registry_state"]["url"].rsplit("/", 1)[1]
    page = catalog.decode("utf-8", "replace")
    for year in range(FIRST, last + 1):
        if year not in names:
            found = sorted(set(re.findall(rf"SCUANAGRAFESTAT{tag(year)}\d{{8}}\.csv", page)))
            if not found:
                raise SchoolSitesError(f"file statale dell'a.s. {school_year(year)} non presente nel catalogo MIM")
            names[year] = found[-1]
    return names


def build_snapshots(fetch: Callable[[str], bytes], catalog: bytes, students: dict[str, Any], published: dict[str, Any],
                    towns: dict[str, str], posas: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """`published`: snapshot dell'anno pubblicato; `posas`: snapshot `istat-posas-eta-serie.json` (residenti e Comuni
    per provincia al 1° gennaio)."""
    last = int(published["schoolYear"][:4])
    names = registry_names(students, catalog, last)
    if names[last] != published["sourceFile"]:
        raise SchoolSitesError(f"file dell'anno pubblicato {names[last]} ≠ {published['sourceFile']}")
    files, series, scopes = {}, {c: [] for c in towns}, {}
    for year in range(FIRST, last + 1):
        url = published["sourceUrl"] if year == last else LEAF + names[year]
        body = fetch(url)
        if year == last and hashlib.sha256(body).hexdigest() != published["sha256"]:
            raise SchoolSitesError("file dell'anno pubblicato diverso da quello dello snapshot")
        result = counts(read(body, year), towns)
        files[school_year(year)] = {"url": url, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}
        for code in towns:
            series[code].append(result["municipal"][code])
        scopes[school_year(year)] = {k: result[k] for k in ("tuscany", "italy", "regions")}
    current = scopes[school_year(last)]
    if ({c: v[-1] for c, v in series.items()} != published["municipal"] or current["tuscany"] != published["tuscany"]
            or current["italy"] != published["italy"]):
        raise SchoolSitesError("anno pubblicato diverso dai conteggi dello snapshot pubblicato")
    if any(current["regions"].get(r) for r in NOT_IN_REGISTRY):
        raise SchoolSitesError("sedi presenti in una regione ritenuta fuori anagrafe")
    provinces = posas["provinces"][str(last)]
    kept = {k: v for k, v in provinces.items() if k not in EXCLUDED_PROVINCES}
    tuscany = {k: v for k, v in provinces.items() if k in TUSCANY}
    scope = {
        "tuscany": {"sites": current["tuscany"], "residents": sum(v["total"] for v in tuscany.values()),
                    "municipalities": sum(v["municipalities"] for v in tuscany.values())},
        "italy": {"sites": current["italy"], "residents": sum(v["total"] for v in kept.values()),
                  "municipalities": sum(v["municipalities"] for v in kept.values()),
                  "excludedProvinces": sorted(EXCLUDED_PROVINCES),
                  "coverage": sum(v["total"] for v in kept.values()) / sum(v["total"] for v in provinces.values())},
    }
    for entry in scope.values():
        entry["meanPerMunicipality"] = entry["sites"] / entry["municipalities"]
        entry["per1000"] = entry["sites"] / entry["residents"] * 1000
    if scope["tuscany"]["residents"] != posas["residents"]["tuscany"][str(last)] or scope["italy"]["coverage"] < 0.9:
        raise SchoolSitesError("residenti Toscana diversi dal totale POSAS o copertura Italia sotto il 90%")
    benchmark = {
        "schemaVersion": 1, "year": str(last), "schoolYear": school_year(last), "sourceFile": published["sourceFile"],
        "sha256": published["sha256"], "populationSnapshot": "data/source-snapshots/istat-posas-eta-serie.json",
        "rule": ("Codici scuola statali univoci; valore assoluto = media per Comune (come la media dei 7 Comuni), "
                 "ogni 1.000 = sedi / residenti al 1° gennaio dell'anno di inizio × 1.000."),
        **scope,
        "qualityGate": {"status": "PASS", "note": "conteggi dell'anno pubblicato identici; Trentino-Alto Adige e Valle d'Aosta senza sedi e fuori dal denominatore."},
    }
    history = {
        "schemaVersion": 1, "version": f"mim-sedi-scolastiche-serie-{FIRST}-{last}-v1", "retrieved": dt.date.today().isoformat(),
        "publisher": "Ministero dell'Istruzione e del Merito — Anagrafe scuole statali",
        "rule": published["rule"], "years": [school_year(y) for y in range(FIRST, last + 1)], "files": files,
        "counts": series, "scopes": scopes,
        "qualityGate": {"status": "PASS", "note": f"a.s. {school_year(last)} identico ai conteggi pubblicati per i 7 Comuni, la Toscana e l'Italia."},
    }
    return history, benchmark


def apply(metrics: dict[str, dict[str, Any]], snapshot: dict[str, Any], path: str) -> None:
    """Serie del numero di sedi (valore principale)."""
    metric = metrics[METRIC]
    years = snapshot["years"]
    if years[-1][:4] != str(metric["meta"]["year"]):
        raise SchoolSitesError("serie non allineata all'anno pubblicato")
    for row in metric["rows"]:
        values = snapshot["counts"][row["code"]]
        if values[-1] != row["value"]:
            raise SchoolSitesError(f"{row['town']}: serie {values[-1]} ≠ valore {row['value']}")
        row["series"] = {"years": list(years), "values": list(values)}
    metric["meta"].setdefault("sourceMeta", {})["historySnapshot"] = path
    metric["method"]["historyNote"] = (f"Serie dall'a.s. {years[0]} al {years[-1]} dall'anagrafe MIM di ciascun anno, stessa regola "
                                       "(codici scuola statali univoci).")


def _it(n: int) -> str:
    """Intero con il punto delle migliaia."""
    return f"{n:,}".replace(",", ".")


def apply_benchmark(key: str, metric: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    """Valore assoluto: media per Comune (come la media dei 7 Comuni); ogni 1.000 residenti: rapporto aggregato."""
    if snapshot["year"] != str(metric["meta"]["year"]):
        raise SchoolSitesError("confronto di un altro anno")
    t, i = snapshot["tuscany"], snapshot["italy"]
    metric["meta"]["benchmark"] = {
        # solo ogni 1.000 residenti: la lettura assoluta della Versilia è la somma dei 7 Comuni, non confrontabile
        "year": snapshot["schoolYear"], "tuscany": None, "italy": None,
        "normalized": {"tuscany": t["per1000"], "italy": i["per1000"]},
        "source": "Ministero dell'Istruzione e del Merito — Anagrafe scuole statali, stesso file dei Comuni; Istat POSAS",
        "url": "https://dati.istruzione.it/opendata/opendata/catalogo/elements1/?area=Scuole", "sourceSnapshot": path,
        "note": (f"Stesso file dell'a.s. {snapshot['schoolYear']}, sedi ogni 1.000 residenti al 1° gennaio {snapshot['year']}: "
                 f"Toscana {_it(t['sites'])} / {_it(t['residents'])}; Italia {_it(i['sites'])} / {_it(i['residents'])}, "
                 "senza Trentino-Alto Adige e Valle d'Aosta, le cui scuole non sono nell'anagrafe statale MIM "
                 f"(copertura {str(round(i['coverage'] * 100, 1)).replace('.', ',')}% dei residenti). Nessun confronto sul numero assoluto: la Versilia "
                 "è la somma di sette Comuni."),
    }
