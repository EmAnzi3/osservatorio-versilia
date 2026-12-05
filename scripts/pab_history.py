#!/usr/bin/env python3
"""PAB del Consorzio 1 Toscana Nord: punto 2025 delle serie di interventi e valore programmati (2025–2026).

Il 2025 viene dalle righe dell'Allegato A-1 congelate in `SNAPSHOT` (scripts/pab_a1_2025_extract.py); il 2026 è il valore
già pubblicato. Interventi = righe di attività programmata del Comune (nel 2026 una riga = un codice), valore = somma
degli importi. La lunghezza in km-intervento non ha il 2025: l'A-1 non riporta i metri, che vengono dagli export del
portale del Consorzio, disponibili solo per l'anno in corso. Il PAB 2024 e i precedenti non sono consultabili: la Regione
ne ha oscurato gli allegati (protezione dei dati personali).
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any

SNAPSHOT = "data/source-snapshots/pab-cb1-a1-2025.json"
METRICS = ("pabProgrammedInterventions", "pabProgrammedMaintenanceValue")
METRIC = " + ".join(METRICS)
LENGTH = "pabProgrammedInterventionLength"
YEAR = 2025
PROGRAMMED_CENTS = 1535504956
NOTES = {
    "pabProgrammedInterventions": (
        "Serie dei Piani delle attività di bonifica 2025 e 2026 del Consorzio 1 Toscana Nord (Allegato A-1, attività "
        "programmata). Interventi = righe di attività: nel 2025 lo stesso codice regionale si ripete per i passaggi "
        "successivi sullo stesso tratto, nel 2026 ogni passaggio ha un codice proprio, quindi si confrontano le righe. "
        "PAB 2024 e precedenti non consultabili: la Regione ne ha oscurato gli allegati."),
    "pabProgrammedMaintenanceValue": (
        "Serie dei Piani delle attività di bonifica 2025 e 2026 del Consorzio 1 Toscana Nord: somma degli importi "
        "programmati nell'Allegato A-1 (non spesa sostenuta), attività non programmata esclusa. PAB 2024 e precedenti "
        "non consultabili: la Regione ne ha oscurato gli allegati."),
}
HISTORY_SOURCE = "Regione Toscana / Consorzio 1 Toscana Nord — PAB 2025 e 2026, Allegato A-1"
DISPLAY_NOTES = {
    "pabProgrammedInterventions": (
        "Si confrontano le righe di attività programmata: nel PAB 2025 lo stesso codice si ripete per i passaggi "
        "successivi sullo stesso tratto, nel 2026 ogni passaggio ha un codice proprio. PAB 2024 e precedenti non "
        "consultabili: la Regione ne ha oscurato gli allegati."),
    "pabProgrammedMaintenanceValue": (
        "Importi programmati negli Allegati A-1 dei PAB 2025 e 2026, non spesa sostenuta. PAB 2024 e precedenti non "
        "consultabili: la Regione ne ha oscurato gli allegati."),
}
LENGTH_NOTE = ("Storico non disponibile alla fonte: i metri vengono dagli export del portale del Consorzio, che coprono solo "
               "l'anno in corso; l'Allegato A-1 del PAB 2025 non riporta la lunghezza degli interventi.")


class PabHistoryError(RuntimeError):
    pass


def by_town(snapshot: dict[str, Any]) -> dict[str, dict[str, float]]:
    """{Comune in minuscolo: {rows, amountEur}} dalle righe congelate, dopo i controlli di integrità."""
    records = snapshot["records"]
    blob = json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode()
    if snapshot.get("referenceYear") != YEAR or hashlib.sha256(blob).hexdigest() != snapshot.get("recordsSha256"):
        raise PabHistoryError("righe PAB 2025 modificate")
    if sum(r[3] for r in records) != PROGRAMMED_CENTS or snapshot["totals"]["programmedCents"] != PROGRAMMED_CENTS:
        raise PabHistoryError("somma delle righe PAB 2025 diversa dal totale programmato")
    out: dict[str, dict[str, float]] = {}
    for code, town, _prov, amount, *_ in records:
        if town == "NULL":
            continue
        slot = out.setdefault(town.lower(), {"rows": 0, "cents": 0})
        slot["rows"] += 1
        slot["cents"] += amount
    return {t: {"rows": v["rows"], "amountEur": v["cents"] / 100} for t, v in out.items()}


def apply(metrics: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    towns = by_town(snapshot)
    for key in METRICS:
        m = metrics[key]
        if str(m["meta"]["year"]) != "2026":
            raise PabHistoryError(f"{key}: anno pubblicato {m['meta']['year']}, atteso 2026")
        for row in m["rows"]:
            got = towns.get(row["town"].lower())
            value = row["value"]
            if got is None or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise PabHistoryError(f"{key} {row['town']}: valore 2025 o 2026 mancante")
            first = got["rows"] if key == "pabProgrammedInterventions" else got["amountEur"]
            row["series"] = {"years": [YEAR, 2026], "values": [first, value]}
        m["meta"].setdefault("sourceMeta", {})["historySnapshot"] = path
        m["method"]["historyNote"] = NOTES[key]
        m["meta"]["historySource"] = HISTORY_SOURCE
        m["historyPresentation"] = {"note": DISPLAY_NOTES[key]}
    metrics[LENGTH]["method"]["historyNote"] = LENGTH_NOTE
