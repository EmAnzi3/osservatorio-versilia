#!/usr/bin/env python3
"""Storico del grado di urbanizzazione (DEGURBA) dei sette Comuni: popolazione 2011 e 2021, stesso metodo (lotto 11).

Fonte: file LAU di Eurostat (correspondence tables LAU–NUTS), colonne `DEGURBA` e `COASTAL AREA`, foglio `IT`,
compilati con i dati Istat. Il grado di urbanizzazione si ricalcola quando cambia la griglia di popolazione: il file
LAU 2018 riporta la classificazione con il metodo rivisto sulla popolazione 2011, il file LAU 2021 «Census» quella
sulla popolazione 2021, che deve coincidere con la classificazione Istat pubblicata (geografie funzionali 2021) per
tutti e sette i Comuni, altrimenti lo snapshot non si scrive. I file LAU 2011–2015 usano il metodo precedente (lì
Viareggio è «città», classe 1) e restano fuori dalla serie.

`python3 scripts/degurba_history.py [--dir CARTELLA]` scarica (o legge) i due file e scrive lo snapshot; in build
`apply` aggiunge a `territorialClassification` la serie a due punti (anni 2011 e 2021 = popolazione di riferimento).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = "data/source-snapshots/eurostat-lau-degurba-2011-2021.json"
METRIC = "territorialClassification"
BASE = "https://ec.europa.eu/eurostat/documents/345175/501971/"
FILES = {2011: "EU-28-LAU-2018-NUTS-2016.xlsx", 2021: "EU-27-LAU-2021-Census-NUTS-2021.xlsx"}
FILE_LABELS = {2011: "LAU 2018 (popolazione 2011)", 2021: "LAU 2021 Census (popolazione 2021)"}
CODES = {"046005": "Camaiore", "046013": "Forte dei Marmi", "046018": "Massarosa", "046024": "Pietrasanta",
         "046028": "Seravezza", "046030": "Stazzema", "046033": "Viareggio"}
LABELS = {1: "Città o zone densamente popolate", 2: "Zone a densità intermedia di popolazione",
          3: "Zone rurali o scarsamente popolate"}
PERIOD_LABELS = {"2011": "popolazione 2011", "2021": "popolazione 2021"}
NOTE = ("Grado di urbanizzazione Eurostat/Istat ricalcolato con lo stesso metodo (revisione 2018) sulla popolazione "
        "2011 (file LAU 2018) e sulla popolazione 2021 (file LAU 2021 Census, uguale alla classificazione Istat "
        "pubblicata). Le classificazioni dei file LAU 2011–2015 usano il metodo precedente, in cui Viareggio era «città»: "
        "non sono confrontabili e restano fuori.")
DISPLAY_NOTE = ("Il grado di urbanizzazione si ricalcola solo quando cambia la griglia di popolazione: i due punti sono "
                "la classificazione sulla popolazione 2011 e su quella 2021, con lo stesso metodo.")


class DegurbaError(RuntimeError):
    pass


def parse(raw: bytes) -> dict[str, dict[str, Any]]:
    from openpyxl import load_workbook
    ws = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)["IT"]
    header, out = None, {}
    for row in ws.iter_rows(values_only=True):
        if header is None:
            if row and "LAU CODE" in [str(c).strip().upper() if c else "" for c in row]:
                header = [str(c).strip().upper() if c else "" for c in row]
                code_i = header.index("LAU CODE")
                deg_i = header.index("DEGURBA")
                coast_i = next(i for i, h in enumerate(header) if h.startswith("COASTAL"))
            continue
        code = str(row[code_i] or "").strip()
        if code in CODES:
            if code in out:
                raise DegurbaError(f"{code} ripetuto")
            coast = row[coast_i]
            out[code] = {"degurba": int(row[deg_i]),
                         "coastal": {"yes": True, "no": False, 1: True, 0: False}.get(coast if not isinstance(coast, str) else coast.strip().lower())}
    if header is None or set(out) != set(CODES):
        raise DegurbaError(f"righe dei sette Comuni non trovate: {sorted(out)}")
    return out


def build(raws: dict[int, bytes], published: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """`published`: codice → {degurba, coastalZone} della classificazione pubblicata."""
    parsed = {y: parse(raws[y]) for y in FILES}
    for code, pub in published.items():
        now = parsed[2021][code]
        if now["degurba"] != pub["degurba"] or now["coastal"] != pub["coastalZone"]:
            raise DegurbaError(f"{CODES[code]}: LAU 2021 {now} diverso dalla classificazione pubblicata {pub}")
    return {"schemaVersion": 1, "metric": METRIC, "years": [2011, 2021],
            "files": {str(y): {"url": BASE + f, "label": FILE_LABELS[y], "sha256": hashlib.sha256(raws[y]).hexdigest()} for y, f in FILES.items()},
            "towns": {code: {"town": CODES[code], "degurba": [parsed[2011][code]["degurba"], parsed[2021][code]["degurba"]],
                             "coastal": [parsed[2011][code]["coastal"], parsed[2021][code]["coastal"]]} for code in CODES},
            "qualityGate": {"status": "PASS", "checks": ["popolazione 2021: DEGURBA e zona costiera uguali alla classificazione pubblicata 7/7"]},
            "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def apply(metrics: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    m = metrics[METRIC]
    for row in m["rows"]:
        town = snapshot["towns"][row["code"]]
        if town["degurba"][1] != row["classification"]["degurba"] or row["value"] != row["classification"]["degurba"]:
            raise DegurbaError(f"{row['town']}: classe 2021 dello snapshot diversa da quella pubblicata")
        row["series"] = {"years": snapshot["years"], "values": town["degurba"]}
    m["meta"].setdefault("sourceMeta", {})["historySnapshot"] = path
    m["meta"]["historySource"] = "Eurostat — file LAU 2018 e 2021 Census (dati Istat)"
    m["meta"]["historyPeriodLabels"] = PERIOD_LABELS
    m["method"]["historyNote"] = NOTE
    m["historyPresentation"] = {"note": DISPLAY_NOTE}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", type=Path, help="cartella con i file LAU già scaricati")
    args = parser.parse_args()
    raws = {}
    for year, name in FILES.items():
        if args.dir:
            raws[year] = (args.dir / name).read_bytes()
        else:
            req = urllib.request.Request(BASE + name, headers={"User-Agent": "OsservatorioVersilia/1.0"})
            raws[year] = urllib.request.urlopen(req, timeout=300).read()
    ucs = json.loads((ROOT / "data/source-snapshots/territorio-ucs-v136.json").read_text(encoding="utf-8"))
    names = {v: k for k, v in CODES.items()}
    published = {names[t]: c for t, c in ucs["classifications"].items()}
    snap = build(raws, published)
    (ROOT / SNAPSHOT).write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"DEGURBA: snapshot {SNAPSHOT}", {c: t["degurba"] for c, t in snap["towns"].items()})


if __name__ == "__main__":
    main()
