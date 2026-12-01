#!/usr/bin/env python3
"""Confronto Toscana/Italia della dinamica del litorale 2006–2020 (ISPRA, Tabella 2 per regione).

La Tabella 2 dell'indicatore «Dinamica litoranea» dà per regione e Italia i km di costa mobile analizzata e quelli
stabili (variazione entro ±5 m), in erosione e in avanzamento (oltre 5 m) tra 2006 e 2020: è la stessa
classificazione delle righe comunali pubblicate (universo = km stabili + erosione + avanzamento). Quote = km della
classe / km analizzati × 100. Controllo: erosione + avanzamento = costa modificata, entro 0,1 km. Per l'Italia la
«costa mobile» della tabella supera di circa 36 km la somma delle classi: resta registrata ma non è l'universo.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import re
from typing import Any, Callable

PAGE = "https://indicatoriambientali.isprambiente.it/it/coste/dinamica-litoranea"
LINK = re.compile(r'href="([^"]*Tabella2[^"]*\.xlsx)"', re.I)
BENCHMARK = "data/source-snapshots/ispra-dinamica-litoranea-benchmark-2020.json"
METRIC = "shorelineDynamics"
METRICS = (METRIC,)
HEADER = ("Regione", "Costa totale", None, "Costa naturale", None, "Costa bassa naturale", None, "Rocciosa", None, "Mobile",
          None, "Stabile", None, "Modificata", None, "Erosione", None, "Avanzamento")


class ShorelineError(RuntimeError):
    pass


def _clean(v: Any) -> Any:
    return v.strip() if isinstance(v, str) else v


def parse(raw: bytes) -> dict[str, dict[str, float]]:
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)["Tabella 2"]
    rows = [tuple(_clean(c) for c in r) for r in ws.iter_rows(values_only=True)]
    if tuple(rows[0][:18]) != HEADER:
        raise ShorelineError(f"intestazione inattesa {rows[0][:18]}")
    out = {}
    for r in rows[2:]:
        name = str(r[0] or "").strip().lower()
        if name not in ("toscana", "italia"):
            continue
        mobile, stable, modified, erosion, advance = (float(r[i]) for i in (9, 11, 13, 15, 17))
        if abs(erosion + advance - modified) > 0.1:
            raise ShorelineError(f"{name}: erosione + avanzamento diverso dalla costa modificata")
        analysed = stable + erosion + advance
        out[name] = {"analysedKm": analysed, "mobileKm": mobile, "erosionKm": erosion, "stableKm": stable, "advanceKm": advance,
                     "shares": [erosion / analysed * 100, stable / analysed * 100, advance / analysed * 100]}
    if set(out) != {"toscana", "italia"}:
        raise ShorelineError("righe Toscana o Italia mancanti")
    return out


def build_snapshot(fetch: Callable[[str], bytes]) -> dict[str, Any]:
    links = sorted(set(LINK.findall(fetch(PAGE).decode("utf-8", "replace"))))
    if len(links) != 1:
        raise ShorelineError(f"Tabella 2 non univoca: {links}")
    url = links[0] if links[0].startswith("http") else "https://indicatoriambientali.isprambiente.it" + links[0]
    raw = fetch(url)
    data = parse(raw)
    return {"schemaVersion": 1, "metric": METRIC, "year": "2006–2020", "tuscany": data["toscana"], "italy": data["italia"],
            "source": {"page": PAGE, "url": url, "sha256": hashlib.sha256(raw).hexdigest(), "sheet": "Tabella 2"},
            "rule": "Quota = km della classe / (stabile + erosione + avanzamento) × 100, come per le righe comunali.",
            "qualityGate": {"status": "PASS", "checks": ["erosione + avanzamento = costa modificata entro 0,1 km per Toscana e Italia"]},
            "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def apply_benchmark(key: str, metric: dict[str, Any], snap: dict[str, Any], path: str) -> None:
    if snap["year"] != str(metric["meta"]["year"]):
        raise ShorelineError("confronto non allineato al periodo pubblicato")
    t, i = snap["tuscany"], snap["italy"]
    label = next(r for r in metric["rows"] if not r.get("notApplicable"))["parts"][0]["label"]
    fmt = lambda x: f"{x:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")
    metric["meta"]["benchmark"] = {
        "year": snap["year"], "tuscany": t["shares"][0], "italy": i["shares"][0], "sourceSnapshot": path,
        "source": "ISPRA — Dinamica litoranea, Tabella 2 (dati per regione)", "url": snap["source"]["page"],
        "part": label, "parts": {"tuscany": t["shares"], "italy": i["shares"]},
        "note": (f"Confronto riferito a «{label}». Toscana {fmt(t['analysedKm'])} km di costa bassa classificata, Italia "
                 f"{fmt(i['analysedKm'])} km; stesse classi (±5 m) delle righe comunali."),
    }
