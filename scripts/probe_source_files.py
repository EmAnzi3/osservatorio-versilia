#!/usr/bin/env python3
"""Sonda generica di pagine e file di una fonte, eseguita sui runner GitHub.

`update_source_data.py source-probe --name NOME --url URL [--follow REGEX]`
scarica la pagina o il file e scrive in `data/source-probes/NOME.json` cosa
contiene: per una pagina HTML i collegamenti (e, con `--follow`, la stessa
analisi dei collegamenti che corrispondono); per un foglio Excel i fogli, le
prime righe e le righe dei sette Comuni, della Toscana e dell'Italia; per un
archivio zip l'elenco dei file e l'analisi dei fogli contenuti. Non modifica il
catalogo: serve a scrivere poi l'aggiornatore sul formato reale della fonte.
"""
from __future__ import annotations

import hashlib
import html as htmllib
import io
import json
import re
import time
import http.cookiejar
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "Mozilla/5.0 (compatible; OsservatorioVersilia-data-audit/1.0)"}
CODES = ("046005", "046013", "046018", "046024", "046028", "046030", "046033")
NAMES = ("CAMAIORE", "FORTE DEI MARMI", "MASSAROSA", "PIETRASANTA", "SERAVEZZA", "STAZZEMA", "VIAREGGIO", "TOSCANA", "ITALIA", "LUCCA")
MAX_FOLLOW = 8
HEAD_ROWS = 6
SMALL_SHEET = 300
MAX_HITS = 80
MAX_CSV_HITS = 1500


OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def _legacy_opener() -> urllib.request.OpenerDirector:
    """TLS permissivo (come `LEGACYTLS` in release_period_probes): alcuni server pubblici, per esempio
    dati.salute.gov.it, rifiutano l'handshake con le impostazioni predefinite di OpenSSL 3."""
    import ssl
    context = ssl.create_default_context()
    context.set_ciphers("DEFAULT:@SECLEVEL=0")
    context.minimum_version = ssl.TLSVersion.TLSv1
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                                       urllib.request.HTTPSHandler(context=context))


MAX_BYTES = 150_000_000
PEEK_BYTES = 65536


class TooLarge(Exception):
    def __init__(self, size: int, head: bytes, ctype: str):
        super().__init__(f"{size} byte")
        self.size, self.head, self.ctype = size, head, ctype


def zip_head(head: bytes, limit: int = 6000) -> dict[str, Any]:
    """Primo membro di un archivio ZIP letto dall'inizio del file: nome e primo testo decompresso (intestazioni CSV)."""
    import struct
    import zlib
    if len(head) < 30:
        return {"error": "intestazione ZIP incompleta"}
    method, csize = struct.unpack("<H", head[8:10])[0], struct.unpack("<I", head[18:22])[0]
    nlen, xlen = struct.unpack("<HH", head[26:30])
    name = head[30:30 + nlen].decode("utf-8", errors="replace")
    body = head[30 + nlen + xlen:]
    try:
        text = (zlib.decompressobj(-15).decompress(body) if method == 8 else body)[:limit].decode("utf-8-sig", errors="replace")
    except zlib.error as exc:
        text = f"decompressione non riuscita: {exc}"
    return {"member": name, "method": method, "compressedSize": csize, "text": text}


LARGE_LIMIT = 2_000_000_000
LARGE_DEADLINE = 35 * 60  # secondi per archivio: oltre si registra lo stato invece di far scadere il workflow


def scan_large_zip(url: str, match: str, opener_get=None, deadline: float | None = None, member: str | None = None) -> dict[str, Any]:
    """Archivio ZIP oltre il limite della sonda: lo scarica su disco a blocchi e scorre i CSV riga per riga.
    Restituisce, per colonna, i valori distinti (se al più 80) e le righe che corrispondono a `match` (al più 400)."""
    import csv as _csv
    import tempfile
    pattern = re.compile(match)
    out: dict[str, Any] = {}
    with tempfile.TemporaryFile() as tmp:
        get = opener_get or (lambda u: OPENER.open(urllib.request.Request(u, headers=UA), timeout=600))
        import time as _time
        stop = _time.monotonic() + (LARGE_DEADLINE if deadline is None else deadline)
        with get(url) as r:
            total = 0
            while chunk := r.read(1 << 20):
                total += len(chunk)
                if total > LARGE_LIMIT:
                    return {"error": f"oltre {LARGE_LIMIT} byte"}
                if _time.monotonic() > stop:
                    return {"error": "tempo scaduto durante lo scaricamento", "bytesDownloaded": total}
                tmp.write(chunk)
        tmp.seek(0)
        with zipfile.ZipFile(tmp) as z:
            for name in z.namelist():
                if not name.lower().endswith((".csv", ".txt")) or member and not re.search(member, name):
                    continue
                with z.open(name) as fh:
                    lines = (raw.decode("utf-8-sig", errors="replace") for raw in fh)
                    first = next(lines)
                    sep = "|" if first.count("|") > first.count(";") else ";"
                    header = next(_csv.reader([first], delimiter=sep))
                    distinct: list[dict[str, int]] = [dict() for _ in header]
                    hits, rows = [], 0
                    for line in lines:
                        rows += 1
                        if rows % 100000 == 0 and _time.monotonic() > stop:
                            out[name] = {"header": header, "rows": rows, "hits": hits, "partial": "tempo scaduto durante la lettura"}
                            return out
                        values = next(_csv.reader([line], delimiter=sep), [])
                        for i, v in enumerate(values[:len(header)]):
                            d = distinct[i]
                            if d is not None:
                                d[v] = d.get(v, 0) + 1
                                if len(d) > 80:
                                    distinct[i] = None  # troppi valori: colonna non enumerata
                        if len(hits) < 400 and pattern.search(line):
                            hits.append(values)
                    out[name] = {"header": header, "rows": rows, "hits": hits,
                                 "distinct": {h: d for h, d in zip(header, distinct) if d is not None}}
    return out


def pdf_pages(data: bytes, limit: int = 8000, pages: int = 80, layout: bool = False) -> list[str]:
    """Testo delle pagine di un PDF (al più `pages` pagine, `limit` caratteri ciascuna). Con `layout` il testo conserva
    l'allineamento delle colonne (le celle vuote restano spazi), utile per le tabelle."""
    from pypdf import PdfReader
    kwargs = {"extraction_mode": "layout"} if layout else {}

    def text(page: Any) -> str:
        if "/Contents" not in page:  # pagina senza contenuto (la modalità layout la rifiuta)
            return ""
        return (page.extract_text(**kwargs) or "")[:limit]

    return [text(page) for page in PdfReader(io.BytesIO(data)).pages[:pages]]


def fetch(url: str, tries: int = 3, data: bytes | None = None) -> tuple[bytes, str]:
    # collegamenti con spazi o caratteri non ASCII (documenti di Liferay): codificati come farebbe il browser
    url = urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%~")
    error: Exception | None = None
    opener = OPENER
    for attempt in range(tries):
        try:
            with opener.open(urllib.request.Request(url, data=data, headers=UA), timeout=180) as r:
                size = int(r.headers.get("Content-Length") or 0)
                if size > MAX_BYTES:  # file troppo grande per la sonda: se ne registra solo la dimensione
                    raise TooLarge(size, r.read(PEEK_BYTES), r.headers.get("Content-Type", ""))
                body = r.read(MAX_BYTES + 1)  # anche senza Content-Length la sonda non legge oltre il limite
                if len(body) > MAX_BYTES:
                    raise TooLarge(len(body), body[:PEEK_BYTES], r.headers.get("Content-Type", ""))
                return body, r.headers.get("Content-Type", "")
        except TooLarge:
            raise
        except Exception as exc:  # noqa: BLE001 - la sonda registra ogni errore
            error = exc
            if "HANDSHAKE_FAILURE" in str(exc) and opener is OPENER:
                opener = _legacy_opener()
                continue
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"{type(error).__name__}: {error}")


def cell(v: Any) -> Any:
    return v if v is None or isinstance(v, (int, float, bool)) else str(v)[:120]


def hit(row: list[Any]) -> bool:
    text = " ".join(str(v) for v in row if v is not None).upper()
    return any(c in text for c in CODES) or any(re.search(rf"\b{n}\b", text) for n in NAMES)


def workbook(data: bytes) -> dict[str, Any]:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    sheets = []
    for ws in wb.worksheets:
        if hasattr(ws, "reset_dimensions"):
            ws.reset_dimensions()  # alcuni file dichiarano dimensioni sbagliate (una sola riga)
        head, hits, count = [], [], 0
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            count += 1
            values = [cell(v) for v in row]
            while values and values[-1] is None:
                values.pop()
            if i < SMALL_SHEET:
                head.append(values)
            if i >= HEAD_ROWS and len(hits) < MAX_HITS and hit(values):
                hits.append([i + 1, values])
        # i fogli piccoli (metadati, legende) si riportano interi; degli altri solo l'intestazione
        sheets.append({"name": ws.title, "rows": count, "head": head if count <= SMALL_SHEET else head[:HEAD_ROWS], "hits": hits})
    return {"sheets": sheets}


def csv_table(data: bytes, match: str | None = None) -> dict[str, Any]:
    """CSV: separatore, intestazione, prime righe e righe dei Comuni della Versilia, della Toscana e dell'Italia."""
    import csv as _csv

    text = data.decode("utf-8-sig", errors="replace")
    first = text.splitlines()[0] if text else ""
    sep = max(";,\t|", key=first.count)
    rows = list(_csv.reader(io.StringIO(text), delimiter=sep))
    keep = (lambda r: bool(re.search(match, sep.join(r)))) if match else hit
    hits = [[i + 1, [cell(v) for v in r]] for i, r in enumerate(rows[1:], 1) if keep(r)][:MAX_CSV_HITS]
    return {"separator": sep, "rows": len(rows), "head": [[cell(v) for v in r] for r in rows[:HEAD_ROWS]], "hits": hits}


def links(page: str, url: str) -> list[dict[str, str]]:
    out, seen = [], set()
    for m in re.finditer(r"<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", page, flags=re.I | re.S):
        href = urllib.parse.urljoin(url, htmllib.unescape(m.group(1)))
        if href in seen or href.startswith(("javascript:", "mailto:")):
            continue
        seen.add(href)
        out.append({"url": href, "text": re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()[:200]})
    return out


def forms(page: str, url: str) -> list[dict[str, Any]]:
    out = []
    for m in re.finditer(r"<form\b([^>]*)>(.*?)</form>", page, flags=re.I | re.S):
        attrs, body = m.group(1), m.group(2)
        def attr(name: str, text: str) -> str:
            found = re.search(rf"\b{name}\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", text, re.I)
            return next((g for g in found.groups() if g is not None), "") if found else ""
        fields = []
        for f in re.finditer(r"<(input|select|textarea)\b([^>]*)>(.*?)(?=<(?:input|select|textarea)\b|</form>|$)", body, flags=re.I | re.S):
            options = [[attr("value", o.group(1)), re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", o.group(2))).strip()[:60]]
                       for o in re.finditer(r"<option\b([^>]*)>([^<]*)", f.group(3), flags=re.I)][:40]
            fields.append({"tag": f.group(1).lower(), "name": attr("name", f.group(2)), "type": attr("type", f.group(2)),
                           "value": attr("value", f.group(2))[:120], "options": options})
        out.append({"action": urllib.parse.urljoin(url, attr("action", attrs)), "method": attr("method", attrs) or "get", "fields": fields[:40]})
    return out[:10]


def analyse(url: str, follow: str | None, depth: int = 0, post: str | None = None, match: str | None = None,
            member: str | None = None, deadline: float | None = None) -> dict[str, Any]:
    item: dict[str, Any] = {"url": url, **({"post": post} if post is not None else {})}
    try:
        data, ctype = fetch(url, data=post.encode() if post is not None else None)
    except TooLarge as big:
        item.update(contentType=big.ctype, bytesTotal=big.size, tooLarge=True, headHex=big.head[:64].hex(),
                    headText=big.head[:4000].decode("utf-8", errors="replace") if not big.head.startswith(b"PK") else None)
        if big.head.startswith(b"PK\x03\x04"):
            item["zipHead"] = zip_head(big.head)
            if match:
                item["zipScan"] = scan_large_zip(url, match, member=member, deadline=deadline)
        return item
    except RuntimeError as exc:
        item["error"] = str(exc)
        return item
    item.update(contentType=ctype, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    try:
        if data[:2] == b"PK" and b"xl/" in data[:4000]:
            item["workbook"] = workbook(data)
        elif data[:2] == b"PK" and member and match:
            # Archivio con CSV molto grandi una volta estratti: si scorre solo il membro scelto, riga per riga.
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                item["members"] = [{"name": i.filename, "bytes": i.file_size} for i in z.infolist()]
            item["zipScan"] = scan_large_zip(url, match, opener_get=lambda u: __import__("contextlib").closing(io.BytesIO(data)), member=member)
        elif data[:2] == b"PK":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                item["members"] = [{"name": i.filename, "bytes": i.file_size} for i in z.infolist()]
                item["memberWorkbooks"] = {n: workbook(z.read(n)) for n in z.namelist() if n.lower().endswith((".xlsx", ".xlsm"))}
                item["memberCsv"] = {n: csv_table(z.read(n), match) for n in z.namelist() if n.lower().endswith((".csv", ".txt"))}
        elif data[:5] == b"%PDF-":
            item["pdfPages"] = pdf_pages(data)
            if len(item["pdfPages"]) <= 20:
                # Documenti brevi (tabelle): anche il testo con le colonne allineate.
                item["pdfLayout"] = pdf_pages(data, limit=20000, layout=True)
            if match:
                item["matches"] = [m.group(0) for page in item["pdfPages"] for m in re.finditer(match, page)][:300]
        elif "csv" in ctype.lower() or re.search(r"\.csv(?:[/?#]|$)", url, re.I):
            item["csv"] = csv_table(data, match)
        elif match and ("javascript" in ctype.lower() or re.search(r"\.m?js(?:[?#]|$)", url, re.I)):
            # Script applicativo (pagine che si costruiscono in JavaScript): occorrenze dell'espressione, senza ripetizioni.
            text = data.decode("utf-8", errors="replace")
            seen: list[str] = []
            for m in re.finditer(match, text):
                if m.group(0) not in seen:
                    seen.append(m.group(0))
                if len(seen) >= 300:
                    break
            item["matches"] = seen
        else:
            page = data.decode("utf-8", errors="replace")
            ls = links(page, url)
            item["forms"] = forms(page, url)
            item["scripts"] = [urllib.parse.urljoin(url, s) for s in re.findall(r"<script\b[^>]*src=[\"']([^\"']+)", page, flags=re.I)][:20]
            item["inlineScript"] = "\n".join(re.findall(r"<script\b[^>]*>(.*?)</script>", page, flags=re.I | re.S))[:6000]
            item["links"] = [l for l in ls if re.search(r"\.(xlsx?|zip|csv|ods|pdf)\b", l["url"], re.I) or (follow and re.search(follow, l["url"] + " " + l["text"], re.I))]
            if match:
                item["matches"] = list(dict.fromkeys(m.group(0) for m in re.finditer(match, page)))[:300]
            item["text"] = re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<(script|style)\b.*?</\1>|<[^>]+>", " ", page, flags=re.I | re.S))).strip()[:15000]
            if follow and depth == 0:
                targets = [l["url"] for l in ls if re.search(follow, l["url"] + " " + l["text"], re.I)][:MAX_FOLLOW]
                item["followed"] = [analyse(t, follow, depth + 1) for t in targets]
    except Exception as exc:  # noqa: BLE001
        item["parseError"] = f"{type(exc).__name__}: {exc}"
    return item


def run(name: str, url: str, follow: str | None = None, posts: list[str] | None = None, match: str | None = None,
        member: str | None = None, deadline: float | None = None) -> Path:
    """`posts`: passi successivi «URL::campi urlencoded» inviati in POST nella stessa sessione."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,60}", name):
        raise RuntimeError("Nome della sonda non valido: minuscole, cifre e trattini")
    path = ROOT / "data" / "source-probes" / f"{name}.json"
    probe = {"schemaVersion": 1, "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             "note": "Sonda: struttura della fonte consultata; non è un dato pubblicato.", "follow": follow,
             "result": analyse(url, follow, match=match, member=member, deadline=deadline)}
    if posts:
        probe["steps"] = [analyse(target, None, 0, fields) for target, _, fields in (step.partition("::") for step in posts)]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(probe, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Sonda {name} scritta in {path.relative_to(ROOT)}")
    return path
