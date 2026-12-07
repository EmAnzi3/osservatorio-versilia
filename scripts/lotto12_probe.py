#!/usr/bin/env python3
"""Sonde del lotto 12 (eseguite sui runner GitHub, non modificano il catalogo).

`census()`: archivi Istat dei dati per sezione di censimento 2011, 2021 e 2023 (file regionali). Per ogni anno
elenca i file, legge dal tracciato le righe delle variabili PF* e somma per Comune le variabili PF1–PF9 dei sette
Comuni, così da verificare se «famiglie coabitanti» (PF9 nel 2023) ha la stessa definizione negli anni precedenti.

`arera()`: cerca nelle relazioni annuali ARERA e nelle pagine collegate una stima della spesa TARI per un'utenza
domestica tipo con dettaglio regionale (Toscana) e nazionale.

Esiti in `data/source-probes/lotto12-census.json` e `data/source-probes/lotto12-arera.json`.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import re
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "Mozilla/5.0 (compatible; OsservatorioVersilia-data-audit/1.0)"}
CODES = {"46005": "Camaiore", "46013": "Forte dei Marmi", "46018": "Massarosa", "46024": "Pietrasanta",
         "46028": "Seravezza", "46030": "Stazzema", "46033": "Viareggio"}
CENSUS = {
    "2023": "https://esploradati.istat.it/databrowser/DWL/PERMPOP/SUBCOM/Dati_regionali_2023.zip",
    "2021": "https://esploradati.istat.it/databrowser/DWL/PERMPOP/SUBCOM/Dati_regionali_2021.zip",
    "2011": "https://www.istat.it/storage/cartografia/variabili-censuarie/dati-cpa_2011.zip",
}
ARERA = (
    "https://www.arera.it/fileadmin/allegati/relaz_ann/25/VOLUME_1_definitivo.pdf",
    "https://www.arera.it/fileadmin/allegati/relaz_ann/26/RA26_Volume1.pdf",
    "https://www.arera.it/fileadmin/allegati/relaz_ann/26/VOLUME_1.pdf",
    "https://www.arera.it/relazione-annuale",
    "https://www.arera.it/comunicati-operatore/dettaglio/raccolta-dati-ricognizione-delle-articolazioni-dei-corrispettivi-del-settore-rifiuti-anni-2024-25",
    "https://www.arera.it/comunicati-operatore/dettaglio/ricognizione-delle-articolazioni-dei-corrispettivi-rifiuti-24",
)
PF = [f"PF{i}" for i in range(1, 10)]


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _download(url: str, target: Path) -> dict[str, Any]:
    digest = hashlib.sha256()
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=900) as response, target.open("wb") as out:
        while chunk := response.read(1 << 20):
            digest.update(chunk)
            out.write(chunk)
    return {"bytes": target.stat().st_size, "sha256": digest.hexdigest()}


def _code(value: Any) -> str:
    text = str(value or "").strip()
    if text.endswith(".0"):
        text = text[:-2]
    return text.lstrip("0")


def _num(value: Any) -> float:
    if value in (None, ""):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    return float(str(value).replace(".", "").replace(",", ".")) if "," in str(value) else float(value)


def _sum_rows(header: list[str], rows, out: dict[str, Any]) -> None:
    upper = [str(h or "").strip().upper() for h in header]
    out["header"] = upper[:80]
    com = next((i for i, h in enumerate(upper) if h in ("PRO_COM", "PROCOM", "COD_COM_ISTAT", "CODCOM")), None)
    if com is None:
        out["error"] = "colonna del Comune non trovata"
        return
    idx = {v: upper.index(v) for v in PF if v in upper}
    totals = {code: {v: 0.0 for v in idx} | {"sections": 0} for code in CODES}
    for row in rows:
        code = _code(row[com] if com < len(row) else "")
        if code in totals:
            totals[code]["sections"] += 1
            for v, i in idx.items():
                totals[code][v] += _num(row[i] if i < len(row) else 0)
    out["towns"] = {CODES[c]: t for c, t in totals.items()}


def _layout_lines(z: zipfile.ZipFile) -> list[str]:
    lines: list[str] = []
    for name in z.namelist():
        low = name.lower()
        if not any(k in low for k in ("tracciato", "descrizione", "legenda", "variabili")):
            continue
        data = z.read(name)
        if low.endswith((".xlsx", ".xls")):
            try:
                if low.endswith(".xlsx"):
                    import openpyxl
                    book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
                    for sheet in book.worksheets:
                        for row in sheet.iter_rows(values_only=True):
                            text = " | ".join(str(c) for c in row if c not in (None, ""))
                            if re.search(r"\bPF\d", text):
                                lines.append(f"{name}: {text}"[:400])
                else:
                    import xlrd
                    book = xlrd.open_workbook(file_contents=data)
                    for sheet in book.sheets():
                        for r in range(sheet.nrows):
                            text = " | ".join(str(c) for c in sheet.row_values(r) if c not in (None, ""))
                            if re.search(r"\bPF\d", text):
                                lines.append(f"{name}: {text}"[:400])
            except Exception as exc:  # noqa: BLE001
                lines.append(f"{name}: errore {type(exc).__name__}: {exc}"[:300])
        else:
            for raw in data.decode("latin-1").splitlines():
                if re.search(r"\bPF\d", raw):
                    lines.append(f"{name}: {raw}"[:400])
    return lines


def census() -> Path:
    out: dict[str, Any] = {"schemaVersion": 1, "createdAt": _now(), "note": "Sonda: non è un dato pubblicato.", "years": {}}
    for year, url in CENSUS.items():
        item: dict[str, Any] = {"url": url}
        tmp = Path(tempfile.mkdtemp(prefix=f"census{year}-"))
        try:
            archive = tmp / "a.zip"
            item.update(_download(url, archive))
            with zipfile.ZipFile(archive) as z:
                names = z.namelist()
                item["members"] = names[:60]
                item["layout"] = _layout_lines(z)[:80]
                tus = [n for n in names if re.search(r"(R09|toscana)", n, re.I) and n.lower().endswith((".xlsx", ".csv", ".xls"))]
                item["tuscanyMembers"] = tus
                for name in tus[:2]:
                    sub: dict[str, Any] = {}
                    data = z.read(name)
                    if name.lower().endswith(".csv"):
                        text = data.decode("latin-1")
                        dialect = ";" if text[:2000].count(";") > text[:2000].count(",") else ","
                        reader = csv.reader(io.StringIO(text), delimiter=dialect)
                        header = next(reader)
                        _sum_rows(header, reader, sub)
                    elif name.lower().endswith(".xlsx"):
                        import openpyxl
                        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
                        sheet = book.worksheets[0]
                        rows = sheet.iter_rows(values_only=True)
                        header = list(next(rows))
                        _sum_rows(header, rows, sub)
                    item.setdefault("tuscany", {})[name] = sub
                nested = [n for n in names if n.lower().endswith(".zip")]
                if nested:
                    item["nestedZips"] = nested[:40]
        except Exception as exc:  # noqa: BLE001
            item["error"] = f"{type(exc).__name__}: {exc}"[:500]
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        out["years"][year] = item
    path = ROOT / "data/source-probes/lotto12-census.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


TERMS = re.compile(r"(utenz[ae] domestic|famiglia tipo|nucleo (familiare )?(di|da) 3|100 m|TARI|tariffa rifiuti|corrispettiv)", re.I)


def arera() -> Path:
    out: dict[str, Any] = {"schemaVersion": 1, "createdAt": _now(), "note": "Sonda: non è un dato pubblicato.", "items": {}}
    for url in ARERA:
        item: dict[str, Any] = {}
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300).read()
            item.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            if raw[:4] == b"%PDF":
                from pypdf import PdfReader
                reader = PdfReader(io.BytesIO(raw))
                item["pages"] = len(reader.pages)
                hits = []
                for n, page in enumerate(reader.pages, 1):
                    text = page.extract_text() or ""
                    if not re.search(r"rifiut", text, re.I):
                        continue
                    for line in text.splitlines():
                        if TERMS.search(line) and (re.search(r"\d", line) or re.search(r"region|toscana|nord|centro|sud", line, re.I)):
                            hits.append({"page": n, "line": line.strip()[:300]})
                    if re.search(r"toscana", text, re.I) and re.search(r"utenz[ae] domestic|famiglia tipo", text, re.I):
                        hits.append({"page": n, "toscanaContext": re.sub(r"\s+", " ", text)[:1500]})
                item["hits"] = hits[:250]
                # Testo integrale delle pagine sulla spesa dell'utenza domestica «tipo» (definizione, panel, dettaglio
                # regionale), individuate dalle didascalie.
                pages = {}
                for n, page in enumerate(reader.pages, 1):
                    text = page.extract_text() or ""
                    if re.search(r"utenza domestica .{0,3}tipo|utenze domestiche .{0,3}tipo", text, re.I) and n > 30:
                        for k in range(max(1, n - 1), min(len(reader.pages), n + 1) + 1):
                            pages[k] = re.sub(r"[ \t]+", " ", reader.pages[k - 1].extract_text() or "")[:9000]
                item["typicalHouseholdPages"] = pages
            else:
                html = raw.decode("utf-8", "replace")
                item["title"] = (re.search(r"<title>(.*?)</title>", html, re.S) or [None, ""])[1].strip()[:200]
                text = re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S))
                item["text"] = re.sub(r"\s+", " ", text)[:4000]
                item["links"] = sorted(set(l for l in re.findall(r'href="([^"]+)"', html)
                                           if re.search(r"\.(pdf|xlsx?|csv|zip)$|rifiut|corrispettiv", l, re.I)))[:80]
        except Exception as exc:  # noqa: BLE001
            item["error"] = f"{type(exc).__name__}: {exc}"[:500]
        out["items"][url] = item
    path = ROOT / "data/source-probes/lotto12-arera.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    print(census(), arera())
