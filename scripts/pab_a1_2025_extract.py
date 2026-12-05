#!/usr/bin/env python3
"""PAB 2025 del Consorzio 1 Toscana Nord: righe dell'Allegato A-1 (attività programmata) dal PDF approvato.

Fonte: DGR Toscana 483 del 15/04/2025, Allegato A1 (banca dati atti della Regione, Contenuto.xml?id=5463447). Le pagine
11–78 della tabella usano un sottoinsieme del font Calibri senza mappa Unicode: il testo estratto è illeggibile. I glifi
hanno però codici privati fissi (uniF001…uniF04C) in un unico oggetto font condiviso da tutte le pagine; la tabella
`GLYPHS` li riconduce ai caratteri (letta sui glifi disegnati, non da OCR). Ogni riga della tabella diventa un record
[codice, Comune, provincia, importo in centesimi, pagina, inizio, fine].

Riscontro: la somma delle righe deve essere il «Totale attività programmata» stampato a pagina 78 (15.355.049,56 euro)
e, con l'«Attività non programmata» (346.000,00 euro), il totale dell'A-1 nell'Allegato B (15.701.049,56 euro).
Uso: python scripts/pab_a1_2025_extract.py <Allegato_A1.pdf> <snapshot.json>   (richiede pymupdf e fontTools)
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import re
import sys
from pathlib import Path

GLYPHS = {1: "C", 2: "1", 3: "T", 4: "N", 5: " ", 6: "-", 7: "P", 8: "A", 9: "B", 10: "2", 11: "0", 12: "5", 13: "l",
          14: "e", 15: "g", 16: "a", 17: "t", 18: "o", 19: "i", 20: "p", 21: "n", 22: "r", 23: "v", 24: ",", 25: "D",
          26: "E", 27: "4", 28: "8", 29: "s", 30: "f", 31: "c", 32: "V", 33: "h", 34: "F", 35: "d", 36: "b", 37: "6",
          38: "/", 39: "3", 40: "9", 41: ".", 42: "M", 43: "L", 44: "u", 45: "7", 46: "m", 47: "Q", 48: "tt", 49: "ff",
          50: "S", 51: "G", 52: "x", 53: "(", 54: ")", 55: "z", 56: "tti", 57: "R", 58: "'", 59: "q", 60: "fi", 61: "ti",
          62: "ffl", 63: "O", 64: "U", 65: ":", 66: "Z", 67: "I", 68: "fl", 69: "j", 70: "y", 71: "ffi", 72: "w", 73: "à",
          74: "?", 75: "H", 76: "+"}
FONT = "DIYWYB+Calibri"
PAGES = range(11, 79)
COLUMNS = (("code", 0, 70), ("descr", 70, 150), ("town", 150, 225), ("prov", 225, 265), ("river", 265, 420),
           ("letter", 420, 445), ("start", 445, 480), ("end", 480, 520), ("amount", 520, 560), ("banks", 560, 600))
CODE = re.compile(r"2025CB1[EP]\d{4}")
AMOUNT = re.compile(r"\d{1,3}(?:\.\d{3})*,\d{2}")
PROGRAMMED_CENTS = 1535504956
UNSCHEDULED_CENTS = 34600000
ALLEGATO_B_A1_CENTS = 1570104956
SOURCE = {
    "act": "DGR Toscana 483 del 15/04/2025", "codprat": "2025DG00000000563", "attachment": "Allegato A1",
    "url": "https://www301.regione.toscana.it/bancadati/atti/Contenuto.xml?id=5463447",
    "detail": "https://www.regione.toscana.it/ricerca-atti#/searchAttiGiunta/detailsAttoGiunta/2025DG00000000563",
}


class PabExtractError(RuntimeError):
    pass


def cents(text: str) -> int:
    if not AMOUNT.fullmatch(text):
        raise PabExtractError(f"importo non valido {text!r}")
    whole, dec = text.replace(".", "").split(",")
    return int(whole) * 100 + int(dec)


def rows_from_pdf(data: bytes) -> list[dict]:
    import pymupdf
    from fontTools.ttLib import TTFont
    doc = pymupdf.open(stream=data, filetype="pdf")
    xref = next(f[0] for f in doc[PAGES[0] - 1].get_fonts() if f[3] == FONT)
    order = TTFont(io.BytesIO(doc.extract_font(xref)[3])).getGlyphOrder()
    out = []
    for pno in PAGES:
        page = doc[pno - 1]
        if xref not in [f[0] for f in page.get_fonts()]:
            raise PabExtractError(f"pagina {pno}: font della tabella assente")
        glyphs = []
        for span in page.get_texttrace():
            if span["font"] != "Calibri" or abs(span["size"] - 4.7) > 0.2:
                continue
            for c in span["chars"]:
                name = order[c[1]]
                if not name.startswith("uniF0"):
                    raise PabExtractError(f"pagina {pno}: glifo senza codice {name}")
                x0, y0, x1, y1 = c[3]
                glyphs.append(((y0 + y1) / 2, x0, x1, GLYPHS[int(name[5:], 16)]))
        glyphs.sort()
        lines, cur = [], []
        for g in glyphs:
            if cur and abs(g[0] - cur[-1][0]) > 2:
                lines.append(cur)
                cur = []
            cur.append(g)
        lines += [cur] if cur else []
        for line in lines:
            line.sort(key=lambda g: g[1])
            cells, word, last = [], [], None
            for _, x0, x1, t in line:
                if last is not None and x0 - last > 3.0:
                    cells.append((word[0][0], "".join(w for _, w in word)))
                    word = []
                word.append((x0, t))
                last = x1
            cells.append((word[0][0], "".join(w for _, w in word)))
            if not CODE.fullmatch(cells[0][1]):
                continue
            row = {"page": pno}
            for x, text in cells:
                key = next((k for k, lo, hi in COLUMNS if lo <= x < hi), None)
                if key is None or key in row:
                    raise PabExtractError(f"pagina {pno}: cella fuori colonna {text!r} a x={x:.1f}")
                row[key] = text
            out.append(row)
    return out


def build(data: bytes) -> dict:
    rows = rows_from_pdf(data)
    for r in rows:
        for k in ("code", "town", "prov", "start", "end", "amount"):
            if k not in r:
                raise PabExtractError(f"pagina {r['page']}: campo {k} mancante")
    records = [[r["code"], r["town"], r["prov"], cents(r["amount"]), r["page"], r["start"], r["end"]] for r in rows]
    total = sum(r[3] for r in records)
    if total != PROGRAMMED_CENTS or total + UNSCHEDULED_CENTS != ALLEGATO_B_A1_CENTS:
        raise PabExtractError(f"somma delle righe {total} diversa dal totale programmato {PROGRAMMED_CENTS}")
    blob = json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode()
    return {
        "schemaVersion": 1, "referenceYear": 2025, "years": [2025, 2026], "consortium": "Consorzio 1 Toscana Nord",
        "source": {**SOURCE, "sizeBytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "pages": [PAGES[0], PAGES[-1]],
                   "extraction": f"glifi del font {FONT} (codici privati uniF001–uniF04C) ricondotti ai caratteri con la "
                                 "tabella GLYPHS di scripts/pab_a1_2025_extract.py; nessun OCR"},
        "recordFields": ["code", "town", "province", "amountCents", "physicalPdfPage", "start", "end"],
        "records": records, "recordsSha256": hashlib.sha256(blob).hexdigest(),
        "totals": {"rows": len(records), "uniqueCodes": len({r[0] for r in records}), "programmedCents": total,
                   "unscheduledCents": UNSCHEDULED_CENTS, "allegatoBA1Cents": ALLEGATO_B_A1_CENTS},
        "rule": ("Interventi = righe dell'A-1 (attività programmata) per Comune: nel PAB 2025 lo stesso codice regionale si "
                 "ripete per i passaggi successivi sullo stesso tratto, nel PAB 2026 ogni passaggio ha un codice proprio "
                 "(5.331 codici, nessuno ripetuto), quindi le righe sono la misura omogenea. Importo = somma delle righe. "
                 "Escluse le righe con Comune NULL e l'attività non programmata."),
        "qualityGate": {"status": "PASS", "checks": [
            "somma delle righe = totale attività programmata stampato (15.355.049,56 euro)",
            "con l'attività non programmata (346.000,00 euro) = totale A-1 dell'Allegato B (15.701.049,56 euro)",
            "ogni riga con codice, Comune, provincia, date e importo nelle colonne attese"]},
        "createdAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


if __name__ == "__main__":
    snap = build(Path(sys.argv[1]).read_bytes())
    Path(sys.argv[2]).write_text(json.dumps(snap, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(snap["totals"])
