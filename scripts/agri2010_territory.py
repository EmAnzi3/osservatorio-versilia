#!/usr/bin/env python3
"""Censimento dell'agricoltura 2010: secondo punto (2010) delle serie di SAU territoriale e superficie irrigata.

Due archivi Istat del censimento 2010, membro con i soli codici, letti riga per riga:
- DICA_UTILTERRUBI («utilizzo dei terreni delle unità agricole»): superficie (ARM) delle unità agricole con terreni (ALA)
  e con coltivazioni (AUC), tutte le altre dimensioni a totale (zona altimetrica, classi di superficie, forma giuridica,
  centro aziendale «totale» 9, tipo di localizzazione «totale» 9), utilizzazione AREAUTI = SAU. È la SAU attribuita al
  Comune in cui si trovano i terreni, la stessa definizione della SAU 2020 pubblicata (unità agricole, DF_..._UA_CROPS_2).
  ALA e AUC devono coincidere. Dalle stesse righe dei totali: seminativi (ARLAND), vite (VINEY) e prati permanenti e
  pascoli (PGRAPM) per il profilo colture 2020 (stesse voci del dataflow DF_..._UA_CROPS_2). L'olivo non ha una voce
  comunale nel 2010 (è dentro le legnose agrarie esclusa la vite, PCROV) e resta senza storico.
- DICA_IRRIGATFG: superficie irrigata (IA) per centro aziendale, tutte le dimensioni a totale e titolo di possesso ALL,
  come l'indicatore IA 2020 (DF_DCAT_CENSAGRIC2020_SURF_IRR_CONS, centro aziendale).

Riscontro: la SAU italiana per localizzazione deve essere quella pubblicata del censimento 2010 (12.856.048 ettari:
a livello nazionale centro aziendale e localizzazione coincidono); la Toscana (ITE1, NUTS 2006) entro l'1% della SAU
pubblicata per centro aziendale (754.345 ettari). Superficie irrigata italiana = 2.418.921 ettari pubblicati. Colture
italiane = superfici pubblicate del censimento 2010 (seminativi 7.009.311, vite 664.296, prati e pascoli 3.434.073 ettari).
"""
from __future__ import annotations

import datetime as dt
import math
from typing import Any, Callable

BASE = "https://esploradati.istat.it/databrowser/DWL/censtatv5db/Agricoltura/"
SAU_URL = BASE + "DICA_UTILTERRUBI-data.zip"
IRR_URL = BASE + "DICA_IRRIGATFG-data.zip"
MEMBER = "DATA ONLY CODES"
SNAPSHOT = "data/source-snapshots/istat-agricoltura-2010-territorio.json"
METRICS = ("agriculturalUsedArea", "irrigatedAgriculturalArea")
METRIC = " + ".join(METRICS) + " + cropProfile (seminativi, vite, prati e pascoli)"
TOWNS = ("046005", "046013", "046018", "046024", "046028", "046030", "046033")
AREAS = ("ITE1", "IT")
SAU_IT = 12856048
SAU_ITE1_CENTER = 754345
IRR_IT = 2418921
YEAR = 2010
CROPS = {"ARLAND": 7009311, "VINEY": 664296, "PGRAPM": 3434073}  # voce Istat: superficie italiana 2010 pubblicata (ha)
CROP_METRIC = "cropProfile"

_S = "[;|,]"


def _v(x: str) -> str:
    return f'"?{x}"?'


def _codes() -> str:
    return "(?:" + "|".join((*TOWNS, *AREAS)) + ")"


def sau_pattern() -> str:
    """SAU per localizzazione: ARM, unità con terreni o con coltivazioni, tutte le dimensioni a totale, AREAUTI."""
    rest = ["TOT", "TOT", "TOT", "TOT", "9", "9", "(?:AREAUTI|" + "|".join(CROPS) + ")"]
    return "^" + _v(_codes()) + _S + _v("ARM") + _S + _v("(?:ALA|AUC)") + _S + _S.join(_v(x) for x in rest) + _S


def irr_pattern() -> str:
    """Superficie irrigata per centro aziendale: IA, tutte le dimensioni a totale, titolo di possesso ALL."""
    rest = ["FIATED", "TOT", "TOT", "TOT", "TOT", "TOT", "ALL", "ALL", "TOT", "ALL", "ALL"]
    return "^" + _v(_codes()) + _S + _v("IA") + _S + _S.join(_v(x) for x in rest) + _S


class Agri2010TerritoryError(RuntimeError):
    pass


def _value(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value < 0:
        raise Agri2010TerritoryError(f"valore non valido {text!r}")
    return value


def read_sau(rows: list[list[str]]) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
    """({codice: SAU per localizzazione}, {codice: {coltura: ettari}}); per ogni voce ALA e AUC una volta ciascuna e uguali."""
    seen: dict[tuple[str, str], dict[str, float]] = {}
    for r in rows:
        if len(r) < 12 or r[10].strip('" ') != str(YEAR):
            raise Agri2010TerritoryError(f"riga SAU inattesa {r[:4]}")
        code, kind, use = r[0].strip('"'), r[2].strip('"'), r[9].strip('"')
        slot = seen.setdefault((code, use), {})
        if kind in slot:
            raise Agri2010TerritoryError(f"SAU {code} {use} {kind} ripetuta")
        slot[kind] = _value(r[11])
    values: dict[str, dict[str, float]] = {}
    for code in (*TOWNS, *AREAS):
        for use in ("AREAUTI", *CROPS):
            got = seen.get((code, use), {})
            if set(got) != {"ALA", "AUC"}:
                raise Agri2010TerritoryError(f"SAU {code} {use}: righe ALA/AUC mancanti {sorted(got)}")
            if abs(got["ALA"] - got["AUC"]) > 0.005:
                raise Agri2010TerritoryError(f"SAU {code} {use}: ALA {got['ALA']} diversa da AUC {got['AUC']}")
            values.setdefault(code, {})[use] = got["ALA"]
    out = {code: v["AREAUTI"] for code, v in values.items()}
    crops = {code: {c: v[c] for c in CROPS} for code, v in values.items()}
    if round(out["IT"]) != SAU_IT:
        raise Agri2010TerritoryError(f"SAU Italia {out['IT']} diversa dal totale pubblicato {SAU_IT}")
    if abs(out["ITE1"] / SAU_ITE1_CENTER - 1) > 0.01:
        raise Agri2010TerritoryError(f"SAU Toscana {out['ITE1']} lontana dal totale pubblicato {SAU_ITE1_CENTER}")
    for crop, published in CROPS.items():
        if round(crops["IT"][crop]) != published:
            raise Agri2010TerritoryError(f"{crop} Italia {crops['IT'][crop]} diversa dal totale pubblicato {published}")
    for code in (*TOWNS, *AREAS):
        if sum(crops[code].values()) > out[code] + 0.005:
            raise Agri2010TerritoryError(f"{code}: colture {crops[code]} oltre la SAU {out[code]}")
    return out, crops


def read_irrigated(rows: list[list[str]]) -> dict[str, float]:
    """{codice: superficie irrigata per centro aziendale}; una riga per area."""
    out: dict[str, float] = {}
    for r in rows:
        if len(r) < 15 or r[13].strip('" ') != str(YEAR):
            raise Agri2010TerritoryError(f"riga irrigazione inattesa {r[:4]}")
        code = r[0].strip('"')
        if code in out:
            raise Agri2010TerritoryError(f"irrigazione {code} ripetuta")
        out[code] = _value(r[14])
    missing = [c for c in (*TOWNS, *AREAS) if c not in out]
    if missing:
        raise Agri2010TerritoryError(f"irrigazione: righe mancanti {missing}")
    if round(out["IT"]) != IRR_IT:
        raise Agri2010TerritoryError(f"superficie irrigata Italia {out['IT']} diversa dal totale pubblicato {IRR_IT}")
    return out


def _table(result: Any, label: str) -> dict[str, Any]:
    tables = [t for t in result.values() if isinstance(t, dict)] if isinstance(result, dict) else []
    if not isinstance(result, dict) or "error" in result or len(tables) != 1 or tables[0].get("partial"):
        raise Agri2010TerritoryError(f"{label}: lettura dell'archivio non completa: {str(result)[:300]}")
    return tables[0]


def build_snapshot(scan: Callable[[str, str, str], dict[str, Any]]) -> dict[str, Any]:
    sau_table = _table(scan(SAU_URL, sau_pattern(), MEMBER), "UTILTERRUBI")
    sau, crops = read_sau(sau_table["hits"])
    irr_table = _table(scan(IRR_URL, irr_pattern(), MEMBER), "IRRIGATFG")
    irr = read_irrigated(irr_table["hits"])
    return {
        "schemaVersion": 2, "referenceYear": YEAR, "years": [YEAR, 2020],
        "source": {"sau": {"url": SAU_URL, "member": MEMBER, "rowsRead": sau_table["rows"]},
                   "irrigated": {"url": IRR_URL, "member": MEMBER, "rowsRead": irr_table["rows"]}},
        "towns": {c: {"sauLocalizedHa": sau[c], "irrigatedHa": irr[c], "cropsHa": crops[c]} for c in TOWNS},
        "checks": {c: {"sauLocalizedHa": sau[c], "irrigatedHa": irr[c], "cropsHa": crops[c]} for c in AREAS},
        "rule": ("SAU = ARM/AREAUTI delle unità agricole con terreni (ALA, uguale alle unità con coltivazioni AUC), tutte le "
                 "dimensioni a totale (centro aziendale e tipo di localizzazione «totale»): terreni attribuiti al Comune in "
                 "cui si trovano; colture ARLAND, VINEY e PGRAPM con le stesse dimensioni. Superficie irrigata = IA per centro aziendale, tutte le dimensioni a totale, possesso ALL."),
        "qualityGate": {"status": "PASS", "checks": [
            "7/7 Comuni con SAU e superficie irrigata", "ogni valore presente una sola volta; ALA = AUC",
            "SAU Italia = 12.856.048 ha pubblicati; Toscana entro l'1% dei 754.345 ha per centro aziendale",
            "superficie irrigata Italia = 2.418.921 ha pubblicati",
            "colture Italia = seminativi 7.009.311, vite 664.296, prati e pascoli 3.434.073 ha pubblicati; colture entro la SAU"]},
        "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


NOTES = {
    "agriculturalUsedArea": ("Serie dei censimenti 2010 e 2020, stessa definizione (terreni localizzati nel Comune, unità "
                             "agricole): il 2010 dall'archivio Istat DICA_UTILTERRUBI, righe dei totali."),
    "irrigatedAgriculturalArea": ("Serie dei censimenti 2010 e 2020, superficie irrigata per centro aziendale: il 2010 "
                                  "dall'archivio Istat DICA_IRRIGATFG, righe dei totali. Istat descrive la superficie "
                                  "irrigata 2010 al netto delle aziende che irrigano solo colture protette o orti "
                                  "familiari; per il 2020 l'esclusione non è dichiarata, il confronto va letto con cautela."),
}
CROP_NOTE = ("Storico dei censimenti 2010 e 2020 per seminativi, vite e prati permanenti e pascoli, stessa definizione "
             "(terreni localizzati nel Comune, unità agricole): il 2010 dall'archivio Istat DICA_UTILTERRUBI, righe dei totali. "
             "Olivo da olio e olive da tavola: storico non disponibile alla fonte, perché nel 2010 Istat pubblica l'olivo a "
             "livello comunale solo dentro le legnose agrarie esclusa la vite.")
FIELDS = {"agriculturalUsedArea": "sauLocalizedHa", "irrigatedAgriculturalArea": "irrigatedHa"}


def apply(metrics: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    towns = snapshot["towns"]
    for key in METRICS:
        m = metrics[key]
        if str(m["meta"]["year"]) != "2020":
            raise Agri2010TerritoryError(f"{key}: anno pubblicato {m['meta']['year']}, atteso 2020")
        for row in m["rows"]:
            value = row["value"]
            if not isinstance(value, (int, float)) or not math.isfinite(value) or str(row.get("year")) != "2020":
                raise Agri2010TerritoryError(f"{key} {row['town']}: valore 2020 non valido")
            row["series"] = {"years": [YEAR, 2020], "values": [towns[row["code"]][FIELDS[key]], value]}
        m["method"]["historyNote"] = NOTES[key]
    if all("cropsHa" in t for t in towns.values()):
        apply_crops(metrics[CROP_METRIC], towns)


def apply_crops(m: dict[str, Any], towns: dict[str, Any]) -> None:
    """Storico per coltura in `row.componentSeries[<voce>]`: mai `row.series`, che il profilo userebbe per tutte le colture.
    Una coltura senza valore 2020 pubblicato (n.d.) resta senza storico in quel Comune."""
    if str(m["meta"]["year"]) != "2020" or m["meta"].get("compositeType") != "agricultureProfile":
        raise Agri2010TerritoryError("cropProfile: atteso il profilo colture 2020")
    for row in m["rows"]:
        if "series" in row:
            raise Agri2010TerritoryError(f"cropProfile {row['town']}: serie di riga inattesa")
        parts = {p["key"]: p for p in row["parts"]}
        if not set(CROPS) <= set(parts):
            raise Agri2010TerritoryError(f"cropProfile {row['town']}: colture mancanti {sorted(set(CROPS) - set(parts))}")
        series = {}
        for crop in CROPS:
            value = parts[crop]["value"]
            if isinstance(value, (int, float)) and math.isfinite(value):
                series[crop] = {"years": [YEAR, 2020], "values": [towns[row["code"]]["cropsHa"][crop], value]}
            elif value is not None:
                raise Agri2010TerritoryError(f"cropProfile {row['town']} {crop}: valore 2020 non valido")
        row["componentSeries"] = series
    m["method"]["historyNote"] = CROP_NOTE
