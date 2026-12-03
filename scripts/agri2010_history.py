#!/usr/bin/env python3
"""Censimento dell'agricoltura 2010: secondo punto (2010) delle serie di aziende agricole e dimensione media aziendale.

Fonte: archivio Istat DICA_NOTGEN («notizie generali», censimento 2010), membro con i soli codici, letto riga per riga.
Si tengono soltanto le righe dei totali (tutte le altre dimensioni a TOT/ALL/TOTAL):
- HO = aziende agricole con centro aziendale nel Comune (stessa definizione dell'indicatore HO del censimento 2020);
- ARU = SAU delle aziende con centro nel Comune (la stessa base della dimensione media 2020);
- HO nella classe di SAU HE_0 = aziende senza SAU; le aziende con SAU (denominatore della dimensione media, FUAA nel
  2020) sono HO − HO(HE_0). Una classe HE_0 assente nell'archivio vale 0 aziende.
La SAU territoriale (per localizzazione dei terreni) e la superficie irrigata non hanno una definizione 2010 equivalente in
questo archivio e restano fuori.

Riscontro: i totali di Toscana (ITE1, codice NUTS 2006 in uso nel 2010) e Italia devono essere quelli pubblicati da Istat
per il censimento 2010 (72.686 e 1.620.884 aziende; 754.345 e 12.856.048 ettari di SAU, arrotondati all'ettaro).
"""
from __future__ import annotations

import datetime as dt
import math
import re
from typing import Any, Callable

URL = "https://esploradati.istat.it/databrowser/DWL/censtatv5db/Agricoltura/DICA_NOTGEN-data.zip"
MEMBER = "DATA ONLY CODES"
SNAPSHOT = "data/source-snapshots/istat-agricoltura-2010-notizie-generali.json"
METRICS = ("agriculturalFarms", "averageAgriculturalFarmSize")
METRIC = " + ".join(METRICS)  # etichetta per il materializzatore delle serie
TOWNS = ("046005", "046013", "046018", "046024", "046028", "046030", "046033")
CHECKS = {"ITE1": (72686, 754345), "IT": (1620884, 12856048)}
YEAR = 2010

_S = "[;|,]"


def _v(x: str) -> str:
    return f'"?{x}"?'


def pattern() -> str:
    """Righe dei totali: Comune o area, tipo di dato, poi tutte le dimensioni a totale (classe di SAU a TOT o HE_0)."""
    codes = "(?:" + "|".join((*TOWNS, *CHECKS)) + ")"

    def one(kind: str, sau: str) -> str:
        rest = ["TOT", sau, "TOT", "TOT", "TOT", "ALL", "TOT", "TOT", "ALL", "TOTAL"]
        return "^" + _v(codes) + _S + _v(kind) + _S + _v("ALL") + _S + _S.join(_v(x) for x in rest) + _S
    return one("HO", "HE_0") + "|" + one("(?:HO|ARU)", "TOT")


class Agri2010Error(RuntimeError):
    pass


def read(rows: list[list[str]]) -> dict[str, dict[str, float]]:
    """{codice: {farms, farmsWithoutSau, sauCenterHa}} dalle righe dei totali; ogni valore deve comparire una sola volta."""
    out: dict[str, dict[str, float]] = {}
    for r in rows:
        if len(r) < 15 or r[13].strip() != str(YEAR):
            raise Agri2010Error(f"riga inattesa {r[:3]}")
        code, kind, sau = r[0].strip('"'), r[1].strip('"'), r[4].strip('"')
        key = {"HO": "farms", "ARU": "sauCenterHa"}[kind] if sau == "TOT" else "farmsWithoutSau"
        value = float(r[14])
        slot = out.setdefault(code, {})
        if key in slot:
            raise Agri2010Error(f"{code} {key} ripetuto")
        slot[key] = value
    for code in (*TOWNS, *CHECKS):
        got = out.get(code, {})
        if "farms" not in got or "sauCenterHa" not in got:
            raise Agri2010Error(f"{code}: totali mancanti")
        got.setdefault("farmsWithoutSau", 0.0)
        if got["farms"] != int(got["farms"]) or got["farmsWithoutSau"] != int(got["farmsWithoutSau"]):
            raise Agri2010Error(f"{code}: aziende non intere")
        if not 0 <= got["farmsWithoutSau"] < got["farms"] or got["sauCenterHa"] < 0:
            raise Agri2010Error(f"{code}: valori incoerenti {got}")
    for code, (farms, sau) in CHECKS.items():
        if out[code]["farms"] != farms or round(out[code]["sauCenterHa"]) != sau:
            raise Agri2010Error(f"{code}: {out[code]} diverso dai totali pubblicati {farms} / {sau}")
    return out


def build_snapshot(scan: Callable[[str, str, str], dict[str, Any]]) -> dict[str, Any]:
    result = scan(URL, pattern(), MEMBER)
    tables = [t for t in result.values() if isinstance(t, dict)] if isinstance(result, dict) else []
    if "error" in result or len(tables) != 1 or tables[0].get("partial"):
        raise Agri2010Error(f"lettura dell'archivio non completa: {str(result)[:300]}")
    values = read(tables[0]["hits"])
    towns = {c: {"farms": int(values[c]["farms"]), "farmsWithSau": int(values[c]["farms"] - values[c]["farmsWithoutSau"]),
                 "sauCenterHa": values[c]["sauCenterHa"]} for c in TOWNS}
    return {
        "schemaVersion": 1, "referenceYear": YEAR, "years": [YEAR, 2020], "source": {"url": URL, "member": MEMBER, "rowsRead": tables[0]["rows"]},
        "towns": towns, "checks": {c: values[c] for c in CHECKS},
        "rule": ("Righe dei totali (tutte le dimensioni a TOT/ALL/TOTAL). Aziende = HO per centro aziendale; aziende con SAU = "
                 "HO − HO nella classe HE_0; SAU = ARU per centro aziendale."),
        "qualityGate": {"status": "PASS", "checks": ["7/7 Comuni con aziende e SAU", "ogni totale presente una sola volta",
                                                     "Toscana e Italia = totali pubblicati del censimento 2010"]},
        "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def apply(metrics: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    towns = snapshot["towns"]
    for key in METRICS:
        m = metrics[key]
        if str(m["meta"]["year"]) != "2020":
            raise Agri2010Error(f"{key}: anno pubblicato {m['meta']['year']}, atteso 2020")
        for row in m["rows"]:
            t = towns[row["code"]]
            first = t["farms"] if key == "agriculturalFarms" else t["sauCenterHa"] / t["farmsWithSau"]
            if not math.isfinite(row["value"]) or str(row.get("year")) != "2020":
                raise Agri2010Error(f"{key} {row['town']}: valore 2020 non valido")
            row["series"] = {"years": [YEAR, 2020], "values": [first, row["value"]]}
        m["method"]["historyNote"] = ("Serie dei censimenti 2010 e 2020, stessa definizione (centro aziendale): il 2010 dall'archivio "
                                      "Istat DICA_NOTGEN, righe dei totali" + (
                                          "; aziende con SAU = aziende meno quelle senza SAU." if key != "agriculturalFarms" else "."))
