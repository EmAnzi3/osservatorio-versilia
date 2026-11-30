#!/usr/bin/env python3
"""Serie 2014–2022 e confronto Toscana/Italia della spesa sociale per area di utenza (Istat, A misura di Comune 10a).

Stesso file del valore pubblicato (`10a-Servizi-sociali-per-tipologia-di-utenza.xlsx`): la Tavola 1.1 dà, per
Comune e anno, le quote della spesa dei Comuni per le sette aree di utenza; la Tavola 1.2 le stesse quote per
provincia e regione (e Italia). La serie prende le quote di ciascun anno per i sette Comuni; l'ultimo anno deve
coincidere con le quote pubblicate. Il confronto usa le righe Toscana e Italia della Tavola 1.2: sono composizioni
della spesa complessiva dei Comuni del territorio, mentre il riepilogo Versilia pubblicato è la media delle sette
quote comunali (scritto nella nota).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import math
import re
from typing import Any, Callable

URL = "https://www.istat.it/storage/misura-comune/10a-Servizi-sociali-per-tipologia-di-utenza.xlsx"
SNAPSHOT = "data/source-snapshots/istat-spesa-sociale-aree-serie.json"
BENCHMARK = "data/source-snapshots/istat-spesa-sociale-aree-benchmark-{year}.json"
METRIC = "socialSpendingByUserArea"
METRICS = (METRIC,)
AREAS = ("Famiglia e minori", "Disabili", "Dipendenze", "Anziani (65 anni e più)", "Immigrati, Rom, Sinti e Caminanti",
         "Povertà, disagio adulti e senza dimora", "Multiutenza")
TOWNS = ("046005", "046013", "046018", "046024", "046028", "046030", "046033")


class SocialSpendingError(RuntimeError):
    pass


def norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value if value is not None else "")).strip()


def share(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = norm(value)
    if text in ("", "(.)", "..", "-", "...", ":"):
        return None
    try:
        return float(text.replace(",", "."))
    except ValueError as error:
        raise SocialSpendingError(f"valore non numerico {value!r}") from error


def table(ws) -> tuple[list[str], list[tuple[int, int]], list[tuple]]:
    """Intestazioni descrittive, (colonna, anno) di ogni quota, righe di dati."""
    rows = list(ws.iter_rows(values_only=True))
    head = next(i for i, r in enumerate(rows) if r and norm(r[0]) == "Ripartizione")
    years_row, areas_row = rows[head], rows[head + 1]
    labels = [norm(c) for c in years_row]
    first = next(i for i, c in enumerate(years_row) if isinstance(c, (int, float)) or re.fullmatch(r"\d{4}", norm(c)))
    columns, year = [], None
    for col in range(first, len(years_row)):
        if norm(years_row[col]):
            year = int(float(norm(years_row[col])))
        if not norm(areas_row[col]):
            continue
        area = norm(areas_row[col])
        expected = AREAS[len([c for c in columns if c[1] == year])]
        if area != expected:
            raise SocialSpendingError(f"{ws.title}: colonna {col} «{area}», attesa «{expected}»")
        columns.append((col, year))
    return labels[:first], columns, rows[head + 2:]


def by_year(row: tuple, columns: list[tuple[int, int]]) -> dict[str, list[float | None]]:
    out: dict[str, list[float | None]] = {}
    for col, year in columns:
        out.setdefault(str(year), []).append(share(row[col] if col < len(row) else None))
    return out


def parse(raw: bytes) -> dict[str, Any]:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    names = {norm(ws.title): ws for ws in wb.worksheets}
    comuni = next(ws for name, ws in names.items() if name.startswith("Tav. 1.1"))
    territori = next(ws for name, ws in names.items() if name.startswith("Tav. 1.2"))
    labels, columns, rows = table(comuni)
    code_col = labels.index("Codice comune Istat")
    towns = {}
    for row in rows:
        code = norm(row[code_col]).zfill(6) if row and row[code_col] is not None else ""
        if code in TOWNS:
            if code in towns:
                raise SocialSpendingError(f"Comune {code} ripetuto")
            towns[code] = by_year(row, columns)
    if sorted(towns) != sorted(TOWNS):
        raise SocialSpendingError(f"Comuni trovati {sorted(towns)}")
    labels2, columns2, rows2 = table(territori)
    if [y for _, y in columns2] != [y for _, y in columns]:
        raise SocialSpendingError("anni diversi tra Tavola 1.1 e Tavola 1.2")
    scopes, seen = {}, []
    for row in rows2:
        cells = [norm(c) for c in row[:len(labels2)]]
        if not any(cells):
            continue
        seen.append(cells)
        rip, reg_code, reg, prov = [c.casefold() for c in (cells + ["", "", "", ""])[:4]]
        # La Tavola 1.2 scrive i totali in maiuscolo («TOTALE», «ITALIA»): confronto senza maiuscole.
        if reg == "toscana" and prov in ("", "toscana", "totale", "totale toscana"):
            scopes.setdefault("tuscany", []).append(by_year(row, columns2))
        elif {rip, reg, prov} & {"italia", "totale italia"} and {rip, reg, prov} <= {"", "italia", "totale", "totale italia"}:
            scopes.setdefault("italy", []).append(by_year(row, columns2))
    for scope in ("tuscany", "italy"):
        if len(scopes.get(scope, [])) != 1:
            tail = [c for c in seen if any(k in " ".join(c).casefold() for k in ("toscana", "italia", "totale")) or not c[3]]
            raise SocialSpendingError(f"riga {scope} non univoca ({len(scopes.get(scope, []))}); righe candidate: {tail[:40]}")
    return {"years": sorted({y for _, y in columns}), "towns": towns, "tuscany": scopes["tuscany"][0], "italy": scopes["italy"][0]}


def published_parts(metric: dict[str, Any]) -> dict[str, list[float]]:
    out = {}
    for row in metric["rows"]:
        if [p["label"] for p in row["parts"]] != list(AREAS):
            raise SocialSpendingError(f"{row['town']}: aree pubblicate {[p['label'] for p in row['parts']]}")
        out[row["code"]] = [p["value"] for p in row["parts"]]
    return out


def build_snapshot(fetch: Callable[[str], bytes], published: dict[str, list[float]], year: int) -> dict[str, Any]:
    raw = fetch(URL)
    data = parse(raw)
    if data["years"][-1] != year:
        raise SocialSpendingError(f"ultimo anno del file {data['years'][-1]} ≠ anno pubblicato {year}")
    for code, values in published.items():
        got = data["towns"][code][str(year)]
        if any(g is None or not math.isclose(g, v, rel_tol=0, abs_tol=1e-9) for g, v in zip(got, values)):
            raise SocialSpendingError(f"{code} {year}: {got} ≠ pubblicato {values}")
    complete = [y for y in data["years"] if all(None not in data["towns"][c][str(y)] for c in TOWNS)]
    first = next(y for y in data["years"] if all(z in complete for z in range(y, year + 1)))
    years = list(range(first, year + 1))
    for code in TOWNS:
        for y in years:
            total = sum(data["towns"][code][str(y)])
            if not math.isclose(total, 100, abs_tol=0.01):
                raise SocialSpendingError(f"{code} {y}: quote che sommano a {total}")
    bench = {}
    for scope in ("tuscany", "italy"):
        values = data[scope][str(year)]
        if None in values or not math.isclose(sum(values), 100, abs_tol=0.01):
            raise SocialSpendingError(f"{scope} {year}: quote {values}")
        bench[scope] = values
    return {
        "schemaVersion": 1, "version": f"istat-spesa-sociale-aree-{years[0]}-{year}-v1", "retrieved": dt.date.today().isoformat(),
        "publisher": "Istat — A misura di Comune, Tavola 10a (spesa per interventi e servizi sociali dei Comuni per tipologia di utenza)",
        "source": {"url": URL, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)},
        "areas": list(AREAS), "years": years, "fileYears": data["years"],
        "towns": {code: {str(y): data["towns"][code][str(y)] for y in years} for code in TOWNS},
        "benchmark": {"year": year, "tuscany": bench["tuscany"], "italy": bench["italy"],
                      "series": {scope: {str(y): data[scope][str(y)] for y in years} for scope in ("tuscany", "italy")}},
        "qualityGate": {"status": "PASS", "note": f"{year} identico alle quote pubblicate dei 7 Comuni; quote di ogni anno con somma 100."},
    }


def split(snapshot: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Serie (SNAPSHOT) e confronto (BENCHMARK) in due file, come gli altri moduli della chiusura."""
    series = {k: v for k, v in snapshot.items() if k != "benchmark"}
    bench = {k: snapshot[k] for k in ("schemaVersion", "retrieved", "publisher", "source", "areas")}
    bench.update(year=snapshot["benchmark"]["year"], tuscany=snapshot["benchmark"]["tuscany"], italy=snapshot["benchmark"]["italy"],
                 qualityGate=snapshot["qualityGate"])
    return series, bench


def apply(metrics: dict[str, dict[str, Any]], snapshot: dict[str, Any], path: str) -> None:
    """Una serie per area (`componentSeries` part-0…6); `series` = area del valore principale."""
    metric = metrics[METRIC]
    years = snapshot["years"]
    if str(years[-1]) != str(metric["meta"]["year"]) or snapshot["areas"] != list(AREAS):
        raise SocialSpendingError("serie non allineata all'anno o alle aree pubblicate")
    for row in metric["rows"]:
        values = [snapshot["towns"][row["code"]][str(y)] for y in years]
        for g, part in enumerate(row["parts"]):
            if not math.isclose(values[-1][g], part["value"], rel_tol=0, abs_tol=1e-9):
                raise SocialSpendingError(f"{row['town']} {part['label']}: serie {values[-1][g]} ≠ valore {part['value']}")
        row["componentSeries"] = {f"part-{g}": {"years": list(years), "values": [v[g] for v in values]} for g in range(len(AREAS))}
        main = [g for g, part in enumerate(row["parts"]) if math.isclose(part["value"], row["value"], rel_tol=0, abs_tol=1e-12)]
        if len(main) != 1:
            raise SocialSpendingError(f"{row['town']}: area del valore principale non univoca")
        row["series"] = dict(row["componentSeries"][f"part-{main[0]}"])
    metric["meta"].setdefault("sourceMeta", {})["historySnapshot"] = path
    metric["meta"]["historyShareOf"] = "spesa sociale del Comune"
    metric["method"]["historyNote"] = (f"Serie {years[0]}–{years[-1]} dalla stessa Tavola Istat 10a (quote della spesa dei Comuni per area "
                                       "di utenza in ciascun anno).")


def apply_benchmark(key: str, metric: dict[str, Any], snap: dict[str, Any], path: str) -> None:
    year = int(metric["meta"]["year"])
    if snap["year"] != year or snap["areas"] != list(AREAS):
        raise SocialSpendingError("confronto non allineato all'anno o alle aree pubblicate")
    label = metric["rows"][0]["parts"][0]["label"]
    metric["meta"]["benchmark"] = {
        "year": str(year), "tuscany": snap["tuscany"][0], "italy": snap["italy"][0],
        "source": "Istat — A misura di Comune, Tavola 10a", "url": snap["source"]["url"], "sourceSnapshot": path,
        "part": label, "parts": {"tuscany": snap["tuscany"], "italy": snap["italy"]},
        "note": (f"Confronto riferito alla quota «{label}». Toscana e Italia: quote Istat della spesa complessiva dei Comuni del "
                 "territorio (Tavola 1.2). Il riepilogo Versilia è invece la media delle sette quote comunali, non la quota della spesa "
                 "complessiva dei sette Comuni."),
    }
