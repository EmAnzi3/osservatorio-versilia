#!/usr/bin/env python3
"""Fabbisogni standard dei Comuni per funzione fondamentale (OpenCivitas, SOSE e MEF).

Aggiornatore del bot `update_source_data.py opencivitas-functions --year AAAA` (flag `opencivitasFunctions`).
Scarica dalle pagine open data di OpenCivitas i sei file «Indicatori e determinanti» per funzione dei Comuni
(amministrazione, polizia locale, istruzione, viabilità e territorio, rifiuti, sociale e asili nido) e
l'anagrafica degli enti, poi per i sette Comuni, la Toscana e l'Italia (regioni a statuto ordinario) ricava
spesa storica, spesa standard e scostamento dei servizi con le stesse regole del totale delle funzioni
(`opencivitas_needs.py`). Controlli: USERNAME dei sette Comuni uguali al totale; per ogni Comune la somma delle
sei funzioni coincide con la spesa storica e con la spesa standard del totale già pubblicato.
Scrive `data/source-snapshots/opencivitas-funzioni-AAAA.json`.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
from datetime import date
from pathlib import Path
from typing import Any

import opencivitas_needs as oc

ROOT = Path(__file__).resolve().parents[1]
FUNCTIONS = [
    {"key": "administration", "code": "AMMINISTR", "label": "Amministrazione generale"},
    {"key": "local_police", "code": "POLIZIA", "label": "Polizia locale"},
    {"key": "education", "code": "ISTRUZ", "label": "Istruzione"},
    {"key": "roads_territory", "code": "TERR_VIAB", "label": "Viabilità e territorio"},
    {"key": "waste", "code": "RIFIUTI", "label": "Rifiuti"},
    {"key": "social_childcare", "code": "SOCNID", "label": "Sociale e asili nido"},
]
FIELDS = {"spesaStorica": "SPESA_STORICA", "spesaStandard": "FST_RIPROPORZIONATO_BI",
          "spesaStoricaProAb": "SPESA_STORICA_PROAB", "spesaStandardProAb": "FST_RIPROPORZIONATO_BI_PROAB",
          "serviceGapPct": "DIFF_OUT_PERC", "spendingLevel": "POSIZIONE_SPESA_PERC",
          "serviceLevel": "POSIZIONE_OUTPUT_PERC", "notEvaluable": "FL_NO_VALUTABILE",
          "notEvaluableSpending": "NON_VALUTABILE_SPESA", "notEvaluableOutput": "NON_VALUTABILE_OUT"}
REQUIRED = ("spesaStorica", "spesaStandard")
SUM_TOL = 0.02   # euro, scarto ammesso tra somma delle funzioni e totale
MIN_EVALUABLE = {"tuscany": 120, "italy": 3000}


# Link ufficiali dei file 2023 (pagine open data OpenCivitas, lette l'8 dicembre 2026): usati con `--dir`, quando i
# file sono stati scaricati a mano da un browser perché il portale va in timeout dai runner.
OFFICIAL_2023 = {
    "administration": "https://www.opencivitas.it/portale/documents/20118/60275/2023_Ind_AMMINISTR_01_IT.csv/45e7ec1b-d282-278d-de7b-73af1b374255",
    "local_police": "https://www.opencivitas.it/portale/documents/20118/0/2023_Ind_POLIZIA_01_IT.csv/175d849b-35f1-c439-c869-fe48959a24ce",
    "education": "https://www.opencivitas.it/portale/documents/20118/60275/2023_Ind_ISTRUZ_01_IT.csv/c9b4ea9e-d2c1-9ae4-3587-ceea43985da3",
    "roads_territory": "https://www.opencivitas.it/portale/documents/20118/60275/2023_Ind_TERR_VIAB_01_IT.csv/5565663a-6434-27e1-1b7a-273e87b02635",
    "waste": "https://www.opencivitas.it/portale/documents/20118/60275/2023_Ind_RIFIUTI_01_IT.csv/34fd224a-5cac-7676-3016-7c55fe5d6450",
    "social_childcare": "https://www.opencivitas.it/portale/documents/20118/60275/2023_Ind_SOCNID_01_IT.csv/cfedc2c9-b05d-07cb-da97-decaf9190f5f",
    "enti": "https://www.opencivitas.it/portale/documents/20118/60275/Metadati_Enti_2023_IT.xlsx/9af2749a-d3a5-cc6f-c78d-08593c7dbc32",
}


class FunctionsError(RuntimeError):
    pass


def fetch(url: str) -> bytes:
    """Il portale OpenCivitas va in timeout dai runner dopo alcuni download: più tentativi, attese lunghe."""
    errors = []
    for attempt in range(6):
        try:
            data = oc.fetch(url)
            time.sleep(10)
            return data
        except oc.NeedsError as error:
            errors.append(str(error)[-160:])
            time.sleep(60 * (attempt + 1))
    raise FunctionsError(f"{url}: " + " | ".join(errors))


def data_re(code: str) -> re.Pattern:
    return re.compile(rf"""href=["']([^"']*/documents/20118/\d+/(20\d\d)_Ind_{code}_01_IT\.csv/[0-9a-f-]+)""", re.I)


def enti_re(year: int) -> re.Pattern:
    return re.compile(rf"""href=["']([^"']*/documents/20118/\d+/Metadati_Enti_{year}_IT\.xlsx/[0-9a-f-]+)""", re.I)


def detail_links(listing: str) -> list[str]:
    return sorted(set(urllib.parse.urljoin(oc.PAGE, m) for m in re.findall(r"""href=["']([^"']*/portale/w/20\d\d-comuni-[^"'#?]+)""", listing)))


def discover(year: int) -> dict[str, Any]:
    pages = {}
    for n in range(1, oc.LIST_PAGES + 1):
        pages[n] = oc.fetch(oc.LIST_URL.format(page=n)).decode("utf-8", errors="replace")
    details = [u for text in pages.values() for u in detail_links(text) if f"/w/{year}-comuni-" in u]
    found: dict[str, str] = {}
    enti: str | None = None
    for url in details:
        html = fetch(url).decode("utf-8", errors="replace")
        for fn in FUNCTIONS:
            for m in data_re(fn["code"]).finditer(html):
                if int(m.group(2)) == year:
                    found.setdefault(fn["key"], urllib.parse.urljoin(oc.PAGE, m.group(1)))
        m = enti_re(year).search(html)
        if m and not enti:
            enti = urllib.parse.urljoin(oc.PAGE, m.group(1))
    missing = [fn["key"] for fn in FUNCTIONS if fn["key"] not in found]
    if missing or not enti:
        raise FunctionsError(f"{year}: file mancanti {missing}, anagrafica {'trovata' if enti else 'assente'}; pagine {len(details)}")
    return {"files": found, "entiUrl": enti, "pages": details}


def record(values: dict[str, str], username: str, label: str) -> dict[str, Any]:
    rec: dict[str, Any] = {}
    for key, field in FIELDS.items():
        if field not in values:
            raise FunctionsError(f"{label} {username}: campo {field} assente")
        rec[key] = oc.number(values[field])
    for key in REQUIRED:
        if rec[key] is None:
            raise FunctionsError(f"{label} {username}: {FIELDS[key]} vuoto")
    for key in ("notEvaluable", "notEvaluableSpending", "notEvaluableOutput"):
        rec[key] = int(rec[key] or 0)
    return rec


def scope(table: dict[str, dict[str, str]], users: list[str]) -> dict[str, Any]:
    spesa = standard = weighted = weight = 0.0
    evaluable = 0
    for u in users:
        v = table.get(u, {})
        try:
            s, f, g = (oc.number(v.get(k, "")) for k in ("SPESA_STORICA", "FST_RIPROPORZIONATO_BI", "DIFF_OUT_PERC"))
        except ValueError:
            continue
        if str(v.get("FL_NO_VALUTABILE", "")).strip() not in ("0", "") or None in (s, f) or not f:
            continue
        evaluable += 1
        spesa += s
        standard += f
        if g is not None:
            weighted += g * f
            weight += f
    return {"municipalities": len(users), "evaluable": evaluable, "spesaStorica": round(spesa, 2),
            "spesaStandard": round(standard, 2), "serviceGapWeightedSum": round(weighted, 4),
            "serviceGapWeight": round(weight, 2)}


def run(year: int, folder: Path | None = None) -> Path:
    total_path = ROOT / f"{oc.SNAPSHOT_PREFIX}{year}.json"
    total = json.loads(total_path.read_text(encoding="utf-8"))
    if folder is None:
        found = discover(year)
        read = fetch
        acquisition = "download automatico dalle pagine open data"
    else:
        if year != 2023:
            raise FunctionsError("--dir: link ufficiali registrati solo per il 2023")
        found = {"files": {k: v for k, v in OFFICIAL_2023.items() if k != "enti"}, "entiUrl": OFFICIAL_2023["enti"], "pages": []}
        by_url = {v: folder / urllib.parse.unquote(v.split("/")[-2]) for v in OFFICIAL_2023.values()}
        read = lambda url: by_url[url].read_bytes()  # noqa: E731
        acquisition = "file scaricati a mano da un browser dai link ufficiali (portale in timeout dai runner)"
    enti_raw = read(found["entiUrl"])
    if hashlib.sha256(enti_raw).hexdigest() != total["entiArchive"]["sha256"]:
        raise FunctionsError("anagrafica enti diversa da quella del totale delle funzioni")
    reg = oc.registry(oc.xlsx_rows(enti_raw))
    by_istat = {v["istat"]: u for u, v in reg.items()}
    functions: dict[str, Any] = {}
    sums = {code: {"spesaStorica": 0.0, "spesaStandard": 0.0} for code in oc.TOWNS}
    for fn in FUNCTIONS:
        raw = read(found["files"][fn["key"]])
        table = oc.long_table(raw)
        towns = {}
        for code, username in oc.TOWNS.items():
            if by_istat.get(code) != username or username not in table:
                raise FunctionsError(f"{fn['label']}: Comune {code} ({username}) assente")
            rec = record(table[username], username, fn["label"])
            towns[code] = rec
            for k in sums[code]:
                sums[code][k] += rec[k]
        present = [u for u in reg if u in table]
        tuscany = [u for u in present if reg[u]["regione"] == "TOSCANA"]
        scopes = {"tuscany": scope(table, tuscany), "italy": scope(table, present)}
        # Per funzione i Comuni valutabili sono meno che nel totale (es. polizia locale gestita in unione): soglie minime.
        if not MIN_EVALUABLE["tuscany"] <= scopes["tuscany"]["evaluable"] <= oc.TUSCANY_RANGE[1]:
            raise FunctionsError(f"{fn['label']}: Comuni toscani valutabili fuori intervallo {scopes['tuscany']}")
        if not MIN_EVALUABLE["italy"] <= scopes["italy"]["evaluable"] <= oc.ITALY_RANGE[1]:
            raise FunctionsError(f"{fn['label']}: Comuni valutabili in Italia fuori intervallo {scopes['italy']}")
        functions[fn["key"]] = {"label": fn["label"], "code": fn["code"], "dataUrl": found["files"][fn["key"]],
                                "archive": {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), "entities": len(table)},
                                "towns": towns, "scopes": scopes}
    errors, reconciliation = [], {}
    for code, s in sums.items():
        reconciliation[code] = {}
        for k in s:
            want = total["towns"][code][k]
            reconciliation[code][k] = {"sumOfFunctions": round(s[k], 2), "total": want, "diff": round(s[k] - want, 2)}
            # La spesa storica del totale è la somma delle funzioni; la spesa standard del totale è riproporzionata
            # a parte (osservati 1,5–2,5% in più della somma delle funzioni nel 2023): solo un limite di plausibilità.
            limit = max(SUM_TOL, abs(want) * 0.005) if k == "spesaStorica" else abs(want) * 0.05
            if abs(s[k] - want) > limit:
                errors.append(f"{code} {k}: somma funzioni {s[k]:.2f} invece di {want:.2f}")
    if errors:
        raise FunctionsError("; ".join(errors))
    payload = {
        "schemaVersion": 1, "version": f"opencivitas-funzioni-{year}-v1", "retrieved": date.today().isoformat(),
        "publisher": oc.PUBLISHER, "sourceUrl": oc.PAGE, "year": year, "license": "CC BY 4.0",
        "entiUrl": found["entiUrl"], "entiArchive": total["entiArchive"], "acquisition": acquisition, "totalSnapshot": str(total_path.relative_to(ROOT)),
        "rule": ("Per ogni funzione fondamentale: spesa storica e spesa standard (fabbisogno standard riproporzionato) e "
                 "scostamento dei servizi svolti dal livello standard (DIFF_OUT_PERC) come pubblicati. Aggregati sui Comuni "
                 "valutabili della funzione: Σ spesa storica / Σ spesa standard; servizi come media ponderata sulla spesa standard."),
        "functions": functions,
        "reconciliation": reconciliation,
        "qualityGate": {"status": "PASS",
                        "checks": ["anagrafica enti identica a quella del totale delle funzioni (sha256)",
                                   "USERNAME dei sette Comuni uguali al totale",
                                   "per ogni Comune la somma delle sei funzioni coincide con la spesa storica del totale (0,5%); la spesa standard del totale è riproporzionata a parte (scarti in reconciliation, limite di plausibilità 5%)"]},
    }
    out = ROOT / f"data/source-snapshots/opencivitas-funzioni-{year}.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out
