#!/usr/bin/env python3
"""Serie e confronto Toscana della classificazione delle aree di balneazione (ARPAT, D.Lgs. 116/2008).

Serie (parte «Aree»): quota delle aree in classe eccellente per Comune costiero. Gli anni 2020–2024 vengono dal PDF ARPAT
«Qualità delle aree di balneazione 2010–2024», letto con le colonne allineate: la posizione di ogni numero rispetto alla
cella dei km dice la classe, e una pagina vale solo se aree eccellenti e aree classificate di tutti i Comuni riproducono
la riga «Totale» (e, dove c'è, il numero di aree di ciascun Comune). Si conservano solo eccellenti e totale. Le pagine 2019 e 2010–2018 hanno un'impaginazione diversa
(colonne non riconducibili alle quattro classi) e non entrano: la serie si ferma al 2020. L'ultimo anno (2025) è il
valore pubblicato. I chilometri per classe non sono nel PDF storico: la parte «km di costa» resta senza serie.

Confronto Toscana 2025 (entrambe le parti): rapporto ARPAT «Il controllo delle acque di balneazione – Stagione 2025»,
tabelle 26 e 27 (aree e km per classe, totale regionale), con la frase del testo come riscontro. La riga della provincia
di Lucca (che coincide con i quattro Comuni costieri della Versilia) deve riprodurre le aree eccellenti del 2024 lette
dal PDF storico e quelle del 2025 pubblicate.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import math
import re
from typing import Any, Callable

HISTORY_PDF = ("https://www.arpat.toscana.it/app/uploads/datiemappe/dati/aree-di-balneazione-classificazioni/"
               "balneazione-qualita-aree-2010-2024.pdf")
REPORT_PDF = "https://www.arpat.toscana.it/app/uploads/2026/07/controllo-acque-balneazione-2025.pdf"
REPORT_PAGE = "https://www.arpat.toscana.it/pubblicazione/il-controllo-delle-acque-di-balneazione-stagione-2025/"
SNAPSHOT = "data/source-snapshots/arpat-balneazione-classi-serie.json"
BENCHMARK = "data/source-snapshots/arpat-balneazione-classi-benchmark-{year}.json"
METRIC = "bathingWaterQuality"
METRICS = (METRIC,)
COASTAL = {"046005": "camaiore", "046013": "forte dei marmi", "046024": "pietrasanta", "046033": "viareggio"}
CLASSES = ("excellent", "good", "sufficient", "poor")
HEAD = re.compile(r"Eccellente|Buon[oa]|Sufficiente|Scars[oa]")
FIRST_YEAR_READ = 2020


class BathingQualityError(RuntimeError):
    pass


def _int(token: str) -> int | None:
    return int(token) if re.fullmatch(r"\d+", token) else None


def _cells(line: str) -> list[tuple[int, int, str]]:
    """Celle di una riga a colonne allineate: testi separati da almeno due spazi, con posizione di inizio e fine."""
    return [(m.start(), m.end(), m.group(0)) for m in re.finditer(r"\S+(?: \S+)*", line)]


def _name(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\(\d+\)|[\d*]+$", "", text.strip())).strip().casefold()


def read_page(page: str) -> tuple[int, dict[str, dict[str, int]]]:
    """Una pagina annuale: {Comune: {classe: aree, "total": aree}} con verifica sulla riga «Totale»."""
    title = re.search(r"Qualità delle aree di balneazione (\d{4})\s*\n", page)
    if not title:
        raise BathingQualityError("titolo della pagina non trovato")
    year = int(title.group(1))
    lines = page.splitlines()
    heads = [(i, [(m.start(), m.end()) for m in HEAD.finditer(l)]) for i, l in enumerate(lines)]
    heads = [(i, h) for i, h in heads if len(h) == 4]
    if len(heads) != 1:
        raise BathingQualityError(f"{year}: intestazione delle quattro classi non univoca")
    head_row, cols = heads[0]
    centers = [(a + b) / 2 for a, b in cols]
    towns, total = {}, None
    # Alcune righe dei laghi interni escono incollate («3Signa2»), anche due Comuni sulla stessa riga: si separa il numero
    # dal testo e si spezza la riga a ogni testo che segue dei numeri; ogni record si riallinea sulla colonna dei km.
    records = []
    for line in lines[head_row + 1:]:
        first = len(records)
        cells, current = _cells(re.sub(r"(?<=\d)(?=[^\d\s,.)])", "  ", line)), []
        for cell in cells:
            if _int(cell[2]) is None and not re.fullmatch(r"\d+,\d+", cell[2]) and any(
                    _int(c[2]) is not None or "," in c[2] for c in current):
                records.append((current, len(records) > first))
                current = []
            current.append(cell)
        records.append((current, len(records) > first))
    records = [(r, later) for r, later in records if any(re.fullmatch(r"\d+,\d+", c[2]) for c in r)
               and any(_int(c[2]) is None and not re.fullmatch(r"\d+,\d+", c[2]) for c in r)]
    # Le righe non condividono colonne fisse (il testo proporzionale sposta ogni riga): la posizione di un numero si misura
    # dalla fine della cella dei km. La colonna «Eccellente» è la distanza mediana del primo numero dopo i km (quasi tutti i
    # Comuni hanno aree eccellenti); le altre classi seguono con gli scarti delle intestazioni.
    def km_of(cells):
        return next(c for c in cells if re.fullmatch(r"\d+,\d+", c[2]))

    firsts = sorted((c[0] + c[1]) / 2 - km_of(r)[1] for r, _ in records
                    for c in [next((c for c in r if c[0] > km_of(r)[0] and _int(c[2]) is not None), None)] if c)
    if not firsts:
        raise BathingQualityError(f"{year}: nessun numero di classe")
    expected = [firsts[len(firsts) // 2] + centers[k] - centers[0] for k in range(4)]
    for cells, later in records:
        km = km_of(cells)
        texts = [c[2] for c in cells if c[0] < km[0] and _int(c[2]) is None]
        if not texts:
            continue
        counts = dict.fromkeys(CLASSES, 0)
        for start, end, text in cells:
            if start <= km[0]:  # numero di aree e km stanno prima delle classi
                continue
            value = _int(text)
            if value is None:
                raise BathingQualityError(f"{year}: cella non numerica {text!r} nelle classi")
            cls = CLASSES[min(range(4), key=lambda k: abs((start + end) / 2 - km[1] - expected[k]))]
            counts[cls] += value
        areas = [_int(c[2]) for c in cells if c[0] < km[0] and _int(c[2]) is not None]
        name = _name(texts[-1])
        if name == "totale":
            # La riga Totale scrive tutte e quattro le classi (anche gli zeri) ma è impaginata più stretta: conta l'ordine.
            after = [_int(c[2]) for c in cells if c[0] > km[0]]
            if len(after) != 4 or None in after:
                raise BathingQualityError(f"{year}: riga Totale senza le quattro classi")
            total = dict(zip(CLASSES, after))
            continue
        counts["total"] = sum(counts[c] for c in CLASSES)
        if areas and areas[-1] != counts["total"]:
            raise BathingQualityError(f"{year} {name}: {counts['total']} aree nelle classi, {areas[-1]} dichiarate")
        if counts["total"] == 0:
            raise BathingQualityError(f"{year} {name}: nessuna area classificata")
        if name in towns:
            raise BathingQualityError(f"{year}: {name} ripetuto")
        towns[name] = counts
    if total is None:
        raise BathingQualityError(f"{year}: riga Totale assente")
    # Verifica sulle grandezze che entrano nella serie: aree eccellenti e aree classificate. La ripartizione tra le classi
    # inferiori (buona/sufficiente/scarsa) non è garantita dalla posizione e non viene usata.
    for label, found, want in (("eccellenti", sum(t["excellent"] for t in towns.values()), total["excellent"]),
                               ("classificate", sum(t["total"] for t in towns.values()), sum(total.values()))):
        if found != want:
            raise BathingQualityError(f"{year}: aree {label} somma {found}, Totale {want}")
    missing = [n for n in COASTAL.values() if n not in towns]
    if missing:
        raise BathingQualityError(f"{year}: Comuni costieri assenti {missing}")
    return year, towns


def read_history(pages: list[str]) -> tuple[dict[int, dict[str, dict[str, int]]], dict[str, Any]]:
    """Anni consecutivi dal più recente; ci si ferma alla prima pagina che non supera la verifica o prima del 2020."""
    years, stopped = {}, None
    for page in pages:
        try:
            year, towns = read_page(page)
        except BathingQualityError as error:
            if not years:
                raise
            stopped = {"page": len(years) + 1, "reason": str(error)}
            break
        if years and year != min(years) - 1:
            stopped = {"year": year, "reason": "anno non consecutivo"}
            break
        if year < FIRST_YEAR_READ:
            stopped = {"year": year, "reason": "impaginazione con colonne non riconducibili alle quattro classi"}
            break
        years[year] = towns
    return years, stopped or {"reason": "fine del documento"}


def read_report(text: str, published: dict[str, dict[str, int]], lucca_2024_excellent: int) -> dict[str, Any]:
    """Totali toscani 2025 (aree e km per classe) dalle tabelle 26 e 27, con la frase del testo e la riga di Lucca."""
    flat = re.sub(r"\s+", " ", text)
    sentence = re.findall(r"con il (\d+,\d)% delle aree \((\d+) su (\d+)\) ed il (\d+,\d)% dei km di costa controllati", flat)
    if len(set(sentence)) != 1:
        raise BathingQualityError("frase di sintesi 2025 non univoca")
    pct_areas, exc_s, tot_s, pct_km = sentence[0]
    t26 = re.search(r"Tabella 26 .*? Totale ((?:\d+ ){9}\d+) ", flat)
    t27 = re.search(r"Tabella 27 .*? Totale ((?:\d+,\d+ ?){9})", flat)
    lucca = re.search(r"Tabella 26 .*? Lucca 21 (\d+) .*? 21 (\d+) ", flat)
    if not (t26 and t27 and lucca):
        raise BathingQualityError("tabelle 26/27 non trovate")
    a = [int(x) for x in t26.group(1).split()]
    k = [float(x.replace(",", ".")) for x in t27.group(1).split()]
    areas = dict(zip(("total", *CLASSES), a[5:10]))
    km = dict(zip(("total", *CLASSES), k[4:9]))
    if (areas["excellent"], areas["total"]) != (int(exc_s), int(tot_s)) or sum(areas[c] for c in CLASSES) != areas["total"]:
        raise BathingQualityError(f"aree 2025 incoerenti: {areas} / frase {exc_s} su {tot_s}")
    if not math.isclose(sum(km[c] for c in CLASSES), km["total"], abs_tol=0.15):
        raise BathingQualityError(f"km 2025 incoerenti: {km}")
    for value, pct in ((areas["excellent"] / areas["total"] * 100, pct_areas), (km["excellent"] / km["total"] * 100, pct_km)):
        if abs(round(value, 1) - float(pct.replace(",", "."))) > 0.05:
            raise BathingQualityError(f"quota {value:.2f} diversa dalla frase {pct}%")
    exc_2024, exc_2025 = int(lucca.group(1)), int(lucca.group(2))
    published_exc = sum(published[c]["excellent"] for c in COASTAL)
    if exc_2024 != lucca_2024_excellent or exc_2025 != published_exc:
        raise BathingQualityError(f"Lucca {exc_2024}/{exc_2025}: attesi {lucca_2024_excellent} (PDF storico) e {published_exc} (pubblicato)")
    return {"areas": areas, "kilometres": km}


def published(snapshot: dict[str, Any]) -> dict[str, dict[str, int]]:
    """Aree per classe 2025 pubblicate (`costa-mare-v123.json`) per Comune costiero."""
    return {code: snapshot["bathingWaterQuality2025"]["towns"][code]["areas"] for code in COASTAL}


def build_snapshot(fetch: Callable[[str], bytes], layout_pages: Callable[[bytes], list[str]],
                   text_pages: Callable[[bytes], list[str]], pub: dict[str, dict[str, int]], year: int) -> dict[str, Any]:
    raw = {HISTORY_PDF: fetch(HISTORY_PDF), REPORT_PDF: fetch(REPORT_PDF)}
    history, stopped = read_history(layout_pages(raw[HISTORY_PDF]))
    if max(history) != year - 1:
        raise BathingQualityError(f"PDF storico fino al {max(history)}, atteso {year - 1}")
    lucca_2024 = sum(history[year - 1][name]["excellent"] for name in COASTAL.values())
    tuscany = read_report(" ".join(text_pages(raw[REPORT_PDF])), pub, lucca_2024)
    years = sorted(history) + [year]
    towns = {code: {str(y): {c: history[y][name][c] for c in ("excellent", "total")} for y in sorted(history)}
             for code, name in COASTAL.items()}
    for code in COASTAL:
        towns[code][str(year)] = {c: pub[code][c] for c in ("excellent", "total")}
    if len(years) < 2:
        raise BathingQualityError("serie con un solo anno")
    return {
        "schemaVersion": 1, "metric": METRIC, "years": years, "towns": towns, "tuscany": {str(year): tuscany},
        "stoppedAt": stopped,
        "source": {"history": HISTORY_PDF, "report": REPORT_PDF, "reportPage": REPORT_PAGE,
                   "files": {u: {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)} for u, b in raw.items()}},
        "rule": ("Classificazione quadriennale ARPAT (D.Lgs. 116/2008); classe dalla posizione del numero rispetto alla "
                 "cella dei km; pagina valida solo se aree eccellenti e classificate dei Comuni riproducono la riga Totale."),
        "qualityGate": {"status": "PASS", "checks": [
            "aree eccellenti e aree classificate = riga Totale in ogni anno letto", "aree per Comune = numero dichiarato dove presente",
            f"provincia di Lucca {year - 1} e {year} = PDF storico e pubblicato", "totali toscani = frase di sintesi del rapporto"]},
        "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def split(snapshot: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    year = snapshot["years"][-1]
    t = snapshot["tuscany"][str(year)]
    bench = {"schemaVersion": 1, "metric": METRIC, "year": year, "tuscanyCounts": t,
             "tuscany": {"areas": t["areas"]["excellent"] / t["areas"]["total"] * 100,
                         "kilometres": t["kilometres"]["excellent"] / t["kilometres"]["total"] * 100},
             "source": {"report": REPORT_PDF, "reportPage": REPORT_PAGE, "file": snapshot["source"]["files"][REPORT_PDF]},
             "rule": "Rapporto ARPAT 2025, tabelle 26 (aree) e 27 (km): eccellenti sul totale regionale.",
             "qualityGate": snapshot["qualityGate"], "createdAt": snapshot["createdAt"]}
    return snapshot, bench


def _share(c: dict[str, int]) -> float:
    return c["excellent"] / c["total"] * 100


def apply(metrics: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    m = metrics[METRIC]
    year = str(m["meta"]["year"])
    years = snapshot["years"]
    if str(years[-1]) != year:
        raise BathingQualityError("serie non allineata all'anno pubblicato")
    for row in m["rows"]:
        if row.get("notApplicable"):
            continue
        t = snapshot["towns"][row["code"]]
        area = row["parts"][0]
        if area["key"] != "areas" or not math.isclose(_share(t[year]), area["value"], rel_tol=0, abs_tol=1e-9):
            raise BathingQualityError(f"{row['town']}: quota delle aree eccellenti non coincide")
        # Solo la parte «Aree»: senza `series` di riga, la parte km non eredita la serie delle aree.
        row["componentSeries"] = {area["selectorLabel"]: {"years": years, "values": [_share(t[str(y)]) for y in years]}}
    m["method"]["historyNote"] = (f"Serie {years[0]}–{years[-1]} della quota di aree eccellenti: {years[0]}–{years[-2]} dal PDF ARPAT "
                                  f"«Qualità delle aree di balneazione 2010–2024», {years[-1]} come pubblicato. Gli anni prima del "
                                  f"{years[0]} hanno un'impaginazione diversa e non sono letti; i km per classe non hanno serie.")


def apply_benchmark(key: str, metric: dict[str, Any], snap: dict[str, Any], path: str) -> None:
    year = int(metric["meta"]["year"])
    if snap["year"] != year:
        raise BathingQualityError("confronto non allineato all'anno pubblicato")
    t, n = snap["tuscany"], snap["tuscanyCounts"]
    labels = [p["label"] for p in metric["rows"][0]["parts"]]
    metric["meta"]["benchmark"] = {
        "year": str(year), "tuscany": t["areas"], "italy": None, "sourceSnapshot": path,
        "source": "ARPAT — Il controllo delle acque di balneazione, stagione 2025", "url": snap["source"]["reportPage"],
        "part": labels[0], "parts": {"tuscany": [t["areas"], t["kilometres"]], "italy": [None, None]},
        "note": (f"Toscana: {n['areas']['excellent']} aree eccellenti su {n['areas']['total']} e "
                 f"{str(n['kilometres']['excellent']).replace('.', ',')} km su {str(n['kilometres']['total']).replace('.', ',')}, "
                 "stessa classificazione ARPAT (dati 2022–2025). Italia non disponibile: ARPAT classifica solo le acque toscane."),
    }
