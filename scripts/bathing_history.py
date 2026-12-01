#!/usr/bin/env python3
"""Serie e confronto Toscana dei campioni di balneazione non conformi (ARPAT, acque marine).

Stessi file e stessa regola del valore pubblicato (`costa-mare-v123.json`): i CSV ARPAT dei campioni di ciascuna
stagione e provincia («dati-balneazione-AAAA-pp.csv», elencati nella pagina delle stagioni precedenti), solo righe
«MARE», deduplica su Codice area + Data + Rout./Suppl., non conforme se Enterococchi intestinali > 200 oppure
Escherichia coli > 500 MPN/100 ml. Per i quattro Comuni costieri della Versilia si contano i campioni della
provincia di Lucca; il confronto è la quota dei campioni marini di tutta la Toscana (province costiere). L'ultima
stagione deve riprodurre i conteggi pubblicati; la serie comprende solo stagioni consecutive leggibili con le stesse
colonne.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import math
import re
from typing import Any, Callable

PAGE = "https://www.arpat.toscana.it/datiemappe/balneazione-in-toscana-dati-relativi-alle-stagioni-precedenti/"
SNAPSHOT = "data/source-snapshots/arpat-balneazione-campioni-serie.json"
BENCHMARK = "data/source-snapshots/arpat-balneazione-campioni-benchmark-{year}.json"
METRIC = "bathingNonCompliantSamples"
METRICS = (METRIC,)
COASTAL = {"046005": "CAMAIORE", "046013": "FORTE DEI MARMI", "046024": "PIETRASANTA", "046033": "VIAREGGIO"}
KINDS = ("all", "routine", "supplementary")
LIMITS = {"enterococci": 200, "ecoli": 500}
LINK = re.compile(r'href="([^"]*dati-balneazione-(\d{4})-([a-z]{2})\.csv)(?:%20|\s)*"', re.I)


class BathingError(RuntimeError):
    pass


def norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value if value is not None else "")).strip()


def links(page: str) -> dict[int, dict[str, str]]:
    """CSV per stagione e provincia elencati nella pagina (gli URL con spazi finali vengono ripuliti)."""
    out: dict[int, dict[str, str]] = {}
    for url, year, prov in LINK.findall(page):
        url = re.sub(r"(%20|\s)+$", "", url.replace("&amp;", "&"))
        if url.startswith("/"):
            url = "https://www.arpat.toscana.it" + url
        out.setdefault(int(year), {})[prov.lower()] = url
    return out


def count(value: Any) -> int | None:
    """Concentrazione MPN/100 ml: intero, con il punto delle migliaia nei CSV («1.354»)."""
    text = norm(value)
    if text == "":
        return None
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", text):
        return int(text.replace(".", ""))
    if re.fullmatch(r"\d+", text):
        return int(text)
    if re.fullmatch(r"\d+[.,]0+", text):
        return int(re.split(r"[.,]", text)[0])
    raise BathingError(f"concentrazione non intera {value!r}")


def columns(head: list[str]) -> dict[str, int]:
    pats = {"prov": r"^prov", "town": r"^comune$", "water": r"mare.?lago", "area": r"^codice area", "date": r"^data( ggmmaa)?$",
            "kind": r"^rout", "ent_op": r"^operatore enteroc", "ent": r"^enteroc", "coli_op": r"^operatore e\.? ?coli",
            "coli": r"^escherichia coli"}
    low = [norm(h).lower() for h in head]
    out = {}
    for key, pat in pats.items():
        hits = [i for i, h in enumerate(low) if re.search(pat, h)]
        if len(hits) != 1:
            raise BathingError(f"colonna {key} non trovata in modo univoco: {head}")
        out[key] = hits[0]
    return out


def exceeds(op: str, value: int | None, limit: int) -> bool:
    if value is None:
        return False
    return value > limit or (op.strip() == ">" and value >= limit)


def cell(value: Any) -> str:
    """Valore di cella come testo: i numeri interi dei fogli Excel senza «.0»."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return "" if value is None else str(value)


def table(raw: bytes) -> list[list[str]]:
    """Righe del file provinciale: CSV «;», oppure foglio Excel (le stagioni più vecchie sono .xls/.xlsx col nome .csv)."""
    if raw[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        import xlrd
        sh = xlrd.open_workbook(file_contents=raw).sheet_by_index(0)
        return [[cell(v) for v in sh.row_values(i)] for i in range(sh.nrows)]
    if raw[:4] == b"PK\x03\x04":
        from openpyxl import load_workbook
        ws = load_workbook(io.BytesIO(raw), read_only=True, data_only=True).worksheets[0]
        return [[cell(v) for v in r] for r in ws.iter_rows(values_only=True)]
    for encoding in ("utf-8", "cp1252", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    return list(csv.reader(text.splitlines(), delimiter=";"))


def unfold(rows: list[list[str]]) -> list[list[str]]:
    """Fogli in cui ogni riga è un'intera riga CSV con la virgola in una sola cella (stagioni ARPAT più vecchie)."""
    filled = [[c for c in r if norm(c)] for r in rows]
    if rows and all(len(r) <= 1 for r in filled) and "," in (filled[0] or [""])[0]:
        return list(csv.reader([r[0] if r else "" for r in filled], delimiter=","))
    return rows


def samples(raw: bytes) -> list[dict[str, Any]]:
    """Campioni marini unici di un file provinciale (deduplica su area, data e tipo)."""
    # Alcune stagioni conservano le virgolette CSV dentro le celle («"Prov."»): si tolgono prima di leggere.
    rows = [[re.sub(r'^\s*"(.*)"\s*$', r"\1", c) for c in r] for r in unfold(table(raw))]
    if not rows:
        raise BathingError("file vuoto")
    col = columns(rows[0])
    seen: dict[tuple, dict[str, Any]] = {}
    for r in rows[1:]:
        if not any(norm(c) for c in r):
            continue
        r = r + [""] * (len(rows[0]) - len(r))
        if norm(r[col["water"]]).upper() != "MARE":
            continue
        kind = norm(r[col["kind"]]).lower()
        if kind.startswith("rout") or kind == "r":
            kind = "routine"
        elif kind.startswith("suppl") or kind == "s":
            kind = "supplementary"
        else:
            raise BathingError(f"tipo di campione {r[col['kind']]!r}")
        key = (norm(r[col["area"]]), norm(r[col["date"]]), kind)
        bad = exceeds(r[col["ent_op"]], count(r[col["ent"]]), LIMITS["enterococci"]) or \
            exceeds(r[col["coli_op"]], count(r[col["coli"]]), LIMITS["ecoli"])
        item = {"town": norm(r[col["town"]]).upper(), "prov": norm(r[col["prov"]]).upper(), "kind": kind, "bad": bad}
        if key in seen and seen[key] != item:
            raise BathingError(f"campione duplicato con esiti diversi {key}")
        seen[key] = item
    return list(seen.values())


def tally(items: list[dict[str, Any]]) -> dict[str, list[int]]:
    out = {k: [0, 0] for k in KINDS}
    for s in items:
        for k in ("all", s["kind"]):
            out[k][0] += int(s["bad"])
            out[k][1] += 1
    return out


def season(fetch: Callable[[str], bytes], urls: dict[str, str]) -> dict[str, Any]:
    items, files = [], {}
    for prov, url in sorted(urls.items()):
        raw = fetch(url)
        files[prov] = {"url": url, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
        items += samples(raw)
    lucca = [s for s in items if s["prov"] == "LU"]
    towns = {code: tally([s for s in lucca if s["town"] == name]) for code, name in COASTAL.items()}
    return {"towns": towns, "versilia": tally([s for s in lucca if s["town"] in COASTAL.values()]),
            "tuscany": tally(items), "files": files}


def published_counts(metric: dict[str, Any]) -> dict[str, dict[str, list[int]]]:
    """Conteggi pubblicati dallo snapshot del catalogo (non conformi, campioni) per Comune costiero."""
    import json
    from pathlib import Path
    snap = json.loads((Path(__file__).resolve().parents[1] / metric["method"]["snapshot"]).read_text(encoding="utf-8"))
    block = snap["bathingNonCompliantSamples2025"]["towns"]
    return {code: {k: [block[code][k]["nonCompliant"], block[code][k]["total"]] for k in KINDS} for code in COASTAL}


def build_snapshot(fetch: Callable[[str], bytes], published: dict[str, Any], year: int) -> dict[str, Any]:
    found = links(fetch(PAGE).decode("utf-8", "replace"))
    if year not in found:
        raise BathingError(f"stagione {year} non elencata")
    seasons, stopped = {}, None
    for y in range(year, min(found) - 1, -1):
        if y not in found or "lu" not in found[y]:
            stopped = {"year": y, "reason": "file della provincia di Lucca non elencato"}
            break
        try:
            seasons[y] = season(fetch, found[y])
        except (BathingError, csv.Error, ValueError) as error:
            if y == year:
                raise
            stopped = {"year": y, "reason": str(error)}
            break
        if any(seasons[y]["towns"][c]["all"][1] == 0 for c in COASTAL):
            stopped = {"year": y, "reason": "Comune costiero senza campioni marini"}
            del seasons[y]
            break
    last = seasons[year]["towns"]
    for code in COASTAL:
        if last[code] != published[code]:
            raise BathingError(f"{COASTAL[code]} {year}: {last[code]} diverso dal pubblicato {published[code]}")
    years = sorted(seasons)
    if len(years) < 2:
        raise BathingError("serie con una sola stagione")
    return {
        "schemaVersion": 1, "metric": METRIC, "years": years,
        "towns": {c: {str(y): seasons[y]["towns"][c] for y in years} for c in COASTAL},
        "versilia": {str(y): seasons[y]["versilia"] for y in years},
        "tuscany": {str(y): seasons[y]["tuscany"] for y in years},
        "stoppedAt": stopped,
        "source": {"page": PAGE, "files": {str(y): seasons[y]["files"] for y in years}},
        "rule": "Righe MARE; deduplica Codice area + Data + Rout./Suppl.; non conforme se Enterococchi > 200 o E. coli > 500 MPN/100 ml.",
        "qualityGate": {"status": "PASS", "checks": [f"{year} identico ai conteggi pubblicati 4/4", "stagioni consecutive con le stesse colonne"]},
        "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def split(snapshot: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    year = snapshot["years"][-1]
    t = snapshot["tuscany"][str(year)]
    bench = {"schemaVersion": 1, "metric": METRIC, "year": year,
             "tuscany": {k: t[k][0] / t[k][1] * 100 for k in KINDS}, "tuscanyCounts": t,
             "source": {"page": snapshot["source"]["page"], "files": snapshot["source"]["files"][str(year)]},
             "rule": snapshot["rule"], "qualityGate": snapshot["qualityGate"], "createdAt": snapshot["createdAt"]}
    return snapshot, bench


def _share(c: list[int]) -> float | None:
    return c[0] / c[1] * 100 if c[1] else None


def apply(metrics: dict[str, Any], snapshot: dict[str, Any], path: str) -> None:
    m = metrics[METRIC]
    year = str(m["meta"]["year"])
    years = snapshot["years"]
    if str(years[-1]) != year:
        raise BathingError("serie non allineata all'anno pubblicato")
    for row in m["rows"]:
        if row.get("notApplicable"):
            continue
        t = snapshot["towns"][row["code"]]
        for part, kind in zip(row["parts"], KINDS):
            if not math.isclose(_share(t[year][kind]), part["value"], rel_tol=0, abs_tol=1e-9):
                raise BathingError(f"{row['town']}: quota {kind} non coincide")
        row["componentSeries"] = {p["selectorLabel"]: {"years": years, "values": [_share(t[str(y)][k]) for y in years]}
                                  for p, k in zip(row["parts"], KINDS)}
        row["series"] = row["componentSeries"][row["parts"][0]["selectorLabel"]]
    m["method"]["historyNote"] = (f"Serie {years[0]}–{years[-1]} dai CSV ARPAT dei campioni di ciascuna stagione (provincia di Lucca), "
                                  "stessa regola del valore pubblicato.")


def apply_benchmark(key: str, metric: dict[str, Any], snap: dict[str, Any], path: str) -> None:
    year = int(metric["meta"]["year"])
    if snap["year"] != year:
        raise BathingError("confronto non allineato all'anno pubblicato")
    t = snap["tuscany"]
    label = metric["rows"][0]["parts"][0]["label"]
    n = snap["tuscanyCounts"]["all"]
    metric["meta"]["benchmark"] = {
        "year": str(year), "tuscany": t["all"], "italy": None, "sourceSnapshot": path,
        "source": "ARPAT — controlli delle acque di balneazione", "url": snap["source"]["page"],
        "part": label, "parts": {"tuscany": [t[k] for k in KINDS], "italy": [None, None, None]},
        "note": (f"Confronto riferito a «{label}»: campioni marini non conformi su tutti i campioni marini unici della Toscana "
                 f"({n[0]} su {n[1]}), stessa regola. Italia non disponibile: ARPAT controlla solo le acque toscane."),
    }
