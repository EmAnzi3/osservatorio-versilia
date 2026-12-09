#!/usr/bin/env python3
"""Patrimonio immobiliare dei Comuni: censimento MEF degli immobili pubblici (ultima rilevazione pubblicata).

`update_source_data.py mef-public-property` (oppure `--dir` con gli archivi già scaricati) legge i 20 archivi
regionali «Amministrazioni Comunali» dei beni immobili e delle detenzioni a favore di terzi pubblicati dal
Dipartimento dell'Economia del MEF (licenza CC BY 4.0) e il file di adempimento, e scrive
`data/source-snapshots/mef-immobili-comunali-AAAA.json` con, per i sette Comuni, la Toscana e l'Italia:

- beni posseduti dal Comune (righe con titolo di proprietà; tipologia amministrazione «Comuni»), distinti in
  fabbricati e terreni;
- stato d'uso dichiarato: utilizzato direttamente, dato interamente a terzi (stato non indicato perché la fonte
  non lo chiede per i beni ceduti), non utilizzato, inutilizzabile, in ristrutturazione o manutenzione, non
  dichiarato (stato vuoto senza cessione a terzi);
- contratti con terzi (righe del file delle detenzioni).

Controlli: per i sette Comuni i beni posseduti e le detenzioni coincidono con i conteggi del file di adempimento;
nessuna riga senza Comune; l'Italia somma le venti regioni.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
import urllib.error
import urllib.request
import zipfile
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parents[1]

YEAR = 2024
PAGES = {
    "immobili": f"https://www.de.mef.gov.it/it/attivita_istituzionali/patrimonio_pubblico/censimento_immobili_pubblici/open_data_immobili/dati_immobili_{YEAR}.html",
    "detenzioni": f"https://www.de.mef.gov.it/it/attivita_istituzionali/patrimonio_pubblico/censimento_immobili_pubblici/open_data_immobili/detenzioni_favore_di_terzi_{YEAR}.html",
}
BASE = f"https://www.de.mef.gov.it/modules/documenti_it/attivo_patrimonio/immobili_{YEAR}"
ADEMPIMENTO = BASE + f"/Dati_Adempimento_Anno_{YEAR}.csv"
UA = {"User-Agent": "Mozilla/5.0 (compatible; OsservatorioVersilia-data-audit/1.0)"}
TOWNS = {"046005": ("Camaiore", "B455"), "046013": ("Forte dei Marmi", "D730"), "046018": ("Massarosa", "F035"),
         "046024": ("Pietrasanta", "G628"), "046028": ("Seravezza", "I622"), "046030": ("Stazzema", "I942"),
         "046033": ("Viareggio", "L833")}
REGIONS = 20
STATES = [
    ("direct", "Utilizzato direttamente"),
    ("third_parties", "Dato interamente a terzi"),
    ("unused", "Non utilizzato"),
    ("unusable", "Inutilizzabile"),
    ("renovation", "In ristrutturazione/manutenzione"),
    ("undeclared", "Non dichiarato"),
]
LABELS = {"direct": "Utilizzati direttamente", "third_parties": "Dati a terzi", "unused": "Non utilizzati",
          "unusable": "Inutilizzabili", "renovation": "In ristrutturazione", "undeclared": "Stato non dichiarato"}


class PropertyError(RuntimeError):
    pass


def fetch(url: str) -> bytes:
    last: Exception | None = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r:
                return r.read()
        except (urllib.error.URLError, ConnectionError, TimeoutError) as error:
            if isinstance(error, urllib.error.HTTPError) and error.code == 404:
                raise
            last = error
            time.sleep(10 * (attempt + 1))
    raise PropertyError(f"{url}: {last}")


def archive_names(page: str, prefix: str) -> list[str]:
    return sorted(set(re.findall(rf"{prefix}_Amministrazioni_Comunali_[A-Z_-]+_{YEAR}\.zip", page)))


def csv_rows(raw: bytes) -> Iterator[dict[str, str]]:
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members = [n for n in z.namelist() if n.lower().endswith(".csv")]
        if len(members) != 1:
            raise PropertyError(f"archivio con {len(members)} CSV")
        text = io.TextIOWrapper(z.open(members[0]), encoding="cp1252", newline="")
        yield from csv.DictReader(text, delimiter=";")


def state(row: dict[str, str]) -> str:
    use = row["Utilizzo del bene"].strip()
    if not use:
        return "third_parties" if row["ui data interamente a terzi"].strip() == "Sì" else "undeclared"
    for key, label in STATES:
        if use == label:
            return key
    raise PropertyError(f"stato d'uso non riconosciuto: {use!r}")


def empty() -> dict[str, Any]:
    return {"owned": 0, "buildings": 0, "land": 0, "states": Counter(), "contracts": 0, "municipalities": set()}


def add_asset(acc: dict[str, Any], row: dict[str, str]) -> None:
    acc["owned"] += 1
    nature = row["Natura del bene"].strip()
    if nature == "FABBRICATO":
        acc["buildings"] += 1
    elif nature == "TERRENO":
        acc["land"] += 1
    else:
        raise PropertyError(f"natura del bene non riconosciuta: {nature!r}")
    acc["states"][state(row)] += 1
    acc["municipalities"].add(row["Cod. Comune (Amministrazione)"].strip())


def finish(acc: dict[str, Any]) -> dict[str, Any]:
    owned = acc["owned"]
    states = {k: acc["states"].get(k, 0) for k, _ in STATES}
    if sum(states.values()) != owned or acc["buildings"] + acc["land"] != owned:
        raise PropertyError("conteggi incoerenti")
    return {"owned": owned, "buildings": acc["buildings"], "land": acc["land"], "contracts": acc["contracts"],
            "municipalities": len(acc["municipalities"]), "states": states,
            "statesPct": {k: round(v / owned * 100, 6) if owned else None for k, v in states.items()}}


def build(load) -> dict[str, Any]:
    """`load(kind, name)` restituisce i byte di un archivio («immobili»/«detenzioni») o del file di adempimento."""
    pages = {k: load("page", k).decode("utf-8", errors="replace") for k in PAGES}
    imm, det = archive_names(pages["immobili"], "Imm"), archive_names(pages["detenzioni"], "Det")
    if len(imm) != REGIONS or len(det) != REGIONS:
        raise PropertyError(f"archivi regionali: {len(imm)} immobili, {len(det)} detenzioni (attesi {REGIONS})")
    codes = {cat: code for code, (_, cat) in TOWNS.items()}
    towns = {code: empty() for code in TOWNS}
    tuscany, italy = empty(), empty()
    files = []
    for kind, names in (("immobili", imm), ("detenzioni", det)):
        for name in names:
            raw = load(kind, name)
            files.append({"name": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()})
            is_tuscany = "_TOSCANA_" in name
            for row in csv_rows(raw):
                if row["Tipologia Amministrazione"].strip() != "Comuni":
                    continue
                cat = row["Cod. Comune (Amministrazione)"].strip()
                if not cat:
                    raise PropertyError(f"{name}: riga senza Comune")
                targets = [italy] + ([tuscany] if is_tuscany else []) + ([towns[codes[cat]]] if cat in codes else [])
                if kind == "immobili":
                    if not row["Titolo proprietà"].strip():
                        continue  # beni avuti da terzi: non sono patrimonio del Comune
                    for acc in targets:
                        add_asset(acc, row)
                else:
                    for acc in targets:
                        acc["contracts"] += 1
    adem_raw = load("adempimento", f"Dati_Adempimento_Anno_{YEAR}.csv")
    adem = {}
    try:
        adem_text = adem_raw.decode("utf-8-sig")
    except UnicodeDecodeError:  # il file 2024 è in Windows-1252, quello 2023 in UTF-8
        adem_text = adem_raw.decode("cp1252")
    for row in csv.DictReader(io.StringIO(adem_text), delimiter=";"):
        if row["Tipologia Amministrazione"] == "Comuni" and row["Cod. Comune (Amministrazione)"] in codes:
            adem[codes[row["Cod. Comune (Amministrazione)"]]] = row
    errors, out_towns = [], {}
    for code, acc in towns.items():
        rec = finish(acc)
        a = adem.get(code)
        if a is None:
            errors.append(f"{code}: assente nel file di adempimento")
        else:
            owned_col = next(c for c in a if c.startswith("Numero beni in propriet"))
            contracts_col = "Numero detenzioni a terzi" if "Numero detenzioni a terzi" in a else None
            if int(a[owned_col]) != rec["owned"]:
                errors.append(f"{code}: beni {rec['owned']} invece di {a[owned_col]}")
            if contracts_col and int(a[contracts_col] or 0) != rec["contracts"]:
                errors.append(f"{code}: contratti {rec['contracts']} invece di {a[contracts_col]}")
            rec["adempimento"] = {"beniProprieta": int(a[owned_col]),
                                  "detenzioniTerzi": int(a[contracts_col] or 0) if contracts_col else None,
                                  "comunicazione": a["Invio comunicazione"], "completezza": a["Dich. di completezza dei dati"]}
        out_towns[code] = {"town": TOWNS[code][0], "cadastral": TOWNS[code][1], **rec}
    if errors:
        raise PropertyError("; ".join(errors))
    return {
        "schemaVersion": 1, "version": f"mef-immobili-comunali-{YEAR}-v1", "retrieved": date.today().isoformat(),
        "publisher": "Ministero dell'Economia e delle Finanze — Dipartimento dell'Economia, censimento degli immobili pubblici",
        "license": "CC BY 4.0", "year": YEAR, "pages": PAGES,
        "rule": ("Beni posseduti: righe dei beni immobili con titolo di proprietà dichiarate dai Comuni (tipologia "
                 "amministrazione «Comuni»), un bene per riga. Stato d'uso come dichiarato; per i beni dati interamente "
                 "a terzi la fonte non riporta lo stato. Contratti con terzi: righe del file delle detenzioni a favore di terzi."),
        "states": [{"key": k, "label": LABELS[k], "sourceValue": v if k not in ("third_parties", "undeclared") else None} for k, v in STATES],
        "towns": out_towns,
        "scopes": {"tuscany": finish(tuscany), "italy": finish(italy)},
        "files": files + [{"name": f"Dati_Adempimento_Anno_{YEAR}.csv", "bytes": len(adem_raw), "sha256": hashlib.sha256(adem_raw).hexdigest()}],
        "qualityGate": {"status": "PASS", "checks": [
            "20 archivi regionali per beni e detenzioni",
            "beni posseduti dei sette Comuni uguali al file di adempimento",
            "contratti con terzi dei sette Comuni uguali alle detenzioni a terzi dichiarate",
            "stato d'uso e natura del bene riconosciuti per ogni riga"]},
    }


def run(folder: Path | None = None) -> Path:
    def load(kind: str, name: str) -> bytes:
        if kind == "page":
            return fetch(PAGES[name]) if folder is None else (folder / f"{name}.html").read_bytes()
        if folder is not None:
            return (folder / name).read_bytes()
        sub = {"immobili": "opendata_imm/", "detenzioni": "opendata_det/", "adempimento": ""}[kind]
        return fetch(f"{BASE}/{sub}{name}")
    payload = build(load)
    OUT = ROOT / f"data/source-snapshots/mef-immobili-comunali-{YEAR}.json"
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return OUT


if __name__ == "__main__":
    import sys

    print(run(Path(sys.argv[1]) if len(sys.argv) > 1 else None))
