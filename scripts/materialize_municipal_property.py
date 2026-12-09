#!/usr/bin/env python3
"""Aggiunge al catalogo effettivo, in build, il patrimonio immobiliare dei Comuni (censimento MEF).

`municipalPropertyUse` non sta in `data/site-data.json`: lo costruisce questo passo dell'overlay di build dallo
snapshot `data/source-snapshots/mef-immobili-comunali-AAAA.json` (`mef_public_property.py`). È una composizione:
quota dei beni posseduti dal Comune per stato d'uso dichiarato, con il numero dei beni come riepilogo. Registra
anche il profilo della fonte nel registro dell'overlay.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "site-data.json"
REGISTRY = ROOT / "data" / "source-registry.json"
KEY = "municipalPropertyUse"
PROFILE = "mef-public-property"
PAGE = "https://www.de.mef.gov.it/it/attivita_istituzionali/patrimonio_pubblico/censimento_immobili_pubblici/open_data_immobili/dati_immobili_2023.html"
SOURCE = "MEF — Censimento degli immobili pubblici"
PROFILE_SPEC = {
    "publisher": "Ministero dell'Economia e delle Finanze — Dipartimento dell'Economia", "frequency": "annual",
    "frequencyLabel": "Annuale (rilevazione dei beni al 31 dicembre, pubblicata l'anno dopo)",
    "expectedRelease": "Nuova rilevazione negli open data del censimento degli immobili pubblici",
    "acquisitionMethod": ("Download dei 20 archivi regionali «Amministrazioni Comunali» dei beni immobili e delle "
                          "detenzioni a favore di terzi e del file di adempimento; conteggio dei beni con titolo di "
                          "proprietà per stato d'uso, riconciliato con i beni dichiarati nell'adempimento."),
    "licenseName": "CC BY 4.0", "licenseUrl": "https://creativecommons.org/licenses/by/4.0/",
}
# Ordine delle parti: la prima è la lettura predefinita.
ORDER = ["unused", "direct", "third_parties", "unusable", "renovation", "undeclared"]
# Etichette distinte anche per Chiedi: «non» non è una parola vuota per l'interprete, e «utilizzati» non deve
# richiamare l'uso diretto quando la domanda chiede dei beni non utilizzati.
SELECTOR = {"unused": "Non utilizzati", "direct": "In uso diretto", "third_parties": "Dati a terzi",
            "unusable": "Inutilizzabili", "renovation": "In ristrutturazione", "undeclared": "Stato d'uso mancante"}


def _enrichment() -> dict:
    ref = PAGE
    return {
        "serie_storica": {"state": "AVAILABLE_MISSING", "evidence": "Il MEF pubblica gli open data del censimento anche per le rilevazioni 2015–2019, 2022 e 2023, con lo stesso formato per regione: la serie non è ancora acquisita.", "sourceReference": ref},
        "sesso": {"state": "NOT_APPLICABLE", "evidence": "I beni appartengono al Comune come ente: la disaggregazione per sesso non ha significato.", "sourceReference": ref},
        "eta": {"state": "NOT_APPLICABLE", "evidence": "I beni appartengono al Comune come ente: la disaggregazione per età non ha significato.", "sourceReference": ref},
        "assoluto_normalizzato": {"state": "AVAILABLE_MISSING", "evidence": "Il numero dei beni per stato d'uso è nello snapshot e nelle parti della metrica; superfici e cubature sono nei file MEF ma non sono acquisite.", "sourceReference": ref},
        "numeratore_denominatore": {"state": "AVAILABLE_MISSING", "evidence": "Numeratore (beni con lo stato d'uso) e denominatore (beni posseduti) sono nello snapshot e nelle parti della metrica, non come campi strutturati separati.", "sourceReference": ref},
        "frequenza_infra_annuale": {"state": "NOT_APPLICABLE", "evidence": "Il censimento rileva i beni una volta l'anno: non esiste una misura infra-annuale.", "sourceReference": ref},
        "categorie_specifiche": {"state": "AVAILABLE_MISSING", "evidence": "I file MEF distinguono la tipologia del bene (abitazione, terreno agricolo, scuola…) e il tipo di contratto con terzi; la metrica usa solo lo stato d'uso.", "sourceReference": ref},
    }


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def latest_snapshot(root: Path | None = None) -> str:
    found = ((root or ROOT) / "data" / "source-snapshots").glob("mef-immobili-comunali-*.json")
    years = sorted((int(m.group(1)), p.name) for p in found if (m := re.fullmatch(r"mef-immobili-comunali-(20\d\d)\.json", p.name)))
    if not years:
        raise RuntimeError("Patrimonio comunale: nessuno snapshot")
    return f"data/source-snapshots/{years[-1][1]}"


def pct(n: int, d: int) -> float:
    return n / d * 100


def parts(counts: dict[str, int], owned: int) -> list[dict]:
    return [{"key": k, "label": SELECTOR[k], "selectorLabel": SELECTOR[k], "value": pct(counts[k], owned), "unit": "percent",
             "count": counts[k]} for k in ORDER]


def build_metric(snapshot: dict, rows_meta: list[dict], path: str) -> dict:
    if snapshot.get("qualityGate", {}).get("status") != "PASS":
        raise RuntimeError("Patrimonio comunale: snapshot senza controllo di qualità")
    year = str(snapshot["year"])
    towns = snapshot["towns"]
    if {r["code"] for r in rows_meta} != set(towns):
        raise RuntimeError("Patrimonio comunale: perimetro dei sette Comuni inatteso")
    rows = []
    for base in rows_meta:
        t = towns[base["code"]]
        p = parts(t["states"], t["owned"])
        rows.append({"town": base["town"], "code": base["code"], "slug": base["slug"], "value": p[0]["value"],
                     "formatted": f"{p[0]['value']:.1f}%".replace(".", ","), "series": None, "normalized": None,
                     "benchmarkValue": p[0]["value"], "parts": p,
                     "summaryValue": t["owned"],
                     "property": {"owned": t["owned"], "buildings": t["buildings"], "land": t["land"], "contracts": t["contracts"]}})
    tot = {k: sum(towns[c]["states"][k] for c in towns) for k in ORDER}
    owned = sum(towns[c]["owned"] for c in towns)
    sc = snapshot["scopes"]
    bench_parts = {s: [sc[s]["statesPct"][k] for k in ORDER] for s in ("tuscany", "italy")}
    return {
        "meta": {
            "key": KEY, "theme": "bilanci", "label": "Patrimonio immobiliare del Comune per stato d'uso",
            "shortLabel": "Immobili comunali per uso",
            "description": ("Beni immobili posseduti dal Comune (fabbricati e terreni) per stato d'uso dichiarato al censimento "
                            "del Ministero dell'Economia. Le quote sono selezionabili separatamente e, per ciascun Comune, sommano al 100%."),
            "unit": "percent", "year": year, "source": SOURCE, "polarity": "neutral", "compositeType": "distribution",
            "selectorLabel": "Stato d'uso", "summaryLabel": "Beni posseduti", "summaryUnit": "number",
            "searchTerms": ["patrimonio immobiliare", "immobili comunali", "beni del comune", "beni non utilizzati",
                            "immobili inutilizzati", "terreni comunali", "fabbricati comunali", "concessioni a terzi"],
            "benchmark": {"year": year, "tuscany": bench_parts["tuscany"][0], "italy": bench_parts["italy"][0],
                          "source": SOURCE, "url": PAGE, "sourceSnapshot": path, "part": SELECTOR[ORDER[0]], "parts": bench_parts,
                          "note": (f"Toscana: beni dei {sc['tuscany']['municipalities']} Comuni che hanno dichiarato beni posseduti; "
                                   f"Italia: {sc['italy']['municipalities']} Comuni. Quote sul totale dei beni posseduti con la stessa regola.")},
            "sourceMeta": {"snapshot": path, "note": "Beni posseduti dei sette Comuni riconciliati con il file di adempimento MEF."},
        },
        "sourceUrl": PAGE,
        "rows": rows,
        "aggregate": {"value": pct(tot[ORDER[0]], owned), "label": "Versilia · quota sui beni dei sette Comuni",
                      "note": f"Quote calcolate sul totale dei {owned:,} beni posseduti dai sette Comuni".replace(",", ".") + ", non come media delle quote comunali.",
                      "parts": parts(tot, owned), "summaryValue": owned, "summaryLabel": "Beni posseduti dai sette Comuni",
                      "summaryNote": "Somma dei beni posseduti dichiarati dai sette Comuni."},
        "normalizedAggregate": None,
        "method": {
            "type": "Elaborazione Osservatorio su dati ufficiali",
            "formula": "Beni posseduti con un dato stato d'uso / beni posseduti dal Comune × 100 (un bene per riga del censimento).",
            "caveat": ("Lo stato d'uso è quello dichiarato da ciascun Comune e la compilazione non è uniforme: per i beni dati "
                       "interamente a terzi la fonte non chiede lo stato, e alcuni Comuni lasciano lo stato vuoto anche per altri "
                       "beni («stato non dichiarato»). Fabbricati e terreni sono contati insieme, un bene per riga: un terreno "
                       "agricolo e un edificio pesano allo stesso modo. «Non utilizzato» non vuol dire abbandonato né "
                       "spreco: può essere un terreno senza destinazione o un bene in attesa di vendita."),
            "coverage": f"7/7 (rilevazione {year})",
        },
    }


def apply(data: dict, registry: dict) -> dict:
    if KEY in data["metrics"]:
        raise RuntimeError(f"Metrica già presente: {KEY}")
    path = latest_snapshot()
    metric = build_metric(load(ROOT / path), data["metrics"]["population"]["rows"], path)
    data["metrics"][KEY] = metric
    theme = data["themes"]["bilanci"]
    keys = theme["metrics"]
    anchor = "financialDebtProfile"
    at = keys.index(anchor) + 1 if anchor in keys else len(keys)
    keys[at:at] = [KEY]
    sections = theme.setdefault("sections", [])
    target = next((s for s in sections if s["key"] == "equilibri"), None)
    if target is not None:
        target.setdefault("metrics", []).append(KEY)
    registry.setdefault("sourceProfiles", {})[PROFILE] = PROFILE_SPEC
    registry.setdefault("sourceProfileByUrl", {})[PAGE] = PROFILE
    registry.setdefault("sourceUrlProfiles", {})[PAGE] = PROFILE
    registry.setdefault("metricOverrides", {})[KEY] = {"profile": PROFILE, "enrichmentDimensions": _enrichment()}
    registry["expectedMetricCount"] = len(data["metrics"])
    registry["expectedExternalMetricCount"] = int(registry.get("expectedExternalMetricCount", 4))
    registry["expectedInlineMetricCount"] = registry["expectedMetricCount"] - registry["expectedExternalMetricCount"]
    return metric


def main() -> None:
    data, registry = load(DATA), load(REGISTRY)
    apply(data, registry)
    DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    REGISTRY.write_text(json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Patrimonio comunale materializzato: {len(data['metrics'])} indicatori nel workspace")


if __name__ == "__main__":
    main()
