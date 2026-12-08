#!/usr/bin/env python3
"""Aggiornatori dalla fonte: rifanno i valori pubblicati da file ufficiali ricostruiti e segnalano le revisioni."""
from __future__ import annotations

import hashlib
import io
import json
import re
import math
import tempfile
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

import agcom_sources
import update_source_data as upd

ROOT = Path(__file__).resolve().parents[1]
HEADER = "id_indicatore,anno,codice_geografia,geografia,den,num,misura_grezza,misura_standardizzata,liminf,limsup,sesso,strato1,strato2"
CODES = {v: k for k, v in upd.ars_legacy.TOWNS.items()}


def zipped(name: str, text: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(name, text)
    return buffer.getvalue()


def ars_export(entry: dict, tuscany: float, override: dict | None = None) -> bytes:
    lines = [HEADER]
    for geo, values in entry["values"].items():
        for period, value in zip(entry["periods"], values):
            value = (override or {}).get((geo, period), value)
            text = str(value).replace(".", ",")
            lines.append(f'{entry["indicatorId"]},{period},{CODES[geo]},{geo},1,1,"{text}","{text}",0,0,totale,,')
            lines.append(f'{entry["indicatorId"]},{period},{CODES[geo]},{geo},1,1,"9,9","9,9",0,0,maschi,,')
    lines.append(f'{entry["indicatorId"]},{entry["periods"][-1]},090,Toscana,1,1,"{tuscany}","{tuscany}",0,0,totale,,')
    return zipped("dati.csv", "\n".join(lines) + "\n")


def ars_cases(tmp: Path) -> None:
    entry = json.loads(upd.ARS_LEGACY.read_text(encoding="utf-8"))["indicators"]["hospitalizedAll"]
    site = json.loads(upd.SITE.read_text(encoding="utf-8"))["metrics"]["hospitalizedAll"]
    tuscany = site["meta"]["benchmark"]["tuscany"]
    same = tmp / "same.zip"
    same.write_bytes(ars_export(entry, tuscany))
    assert upd.update_ars_legacy("hospitalizedAll", same, dry_run=True).lines == [], "lo stesso export non deve cambiare nulla"
    last = entry["periods"][-1]
    revised = tmp / "revised.zip"
    bumped = round(entry["values"]["Massarosa"][-1] + 0.5, 4)
    other_tuscany = round(tuscany + 0.3, 2)
    revised.write_bytes(ars_export(entry, other_tuscany, {("Massarosa", last): bumped}))
    lines = upd.update_ars_legacy("hospitalizedAll", revised, dry_run=True).lines
    assert any("catalogo Massarosa" in line and str(round(bumped, 2)) in line for line in lines), lines
    assert any("catalogo Toscana" in line and str(other_tuscany) in line for line in lines), lines
    newer = dict(entry, periods=entry["periods"] + ["2022-2026"], values={g: v + [1.0] for g, v in entry["values"].items()})
    ahead = tmp / "ahead.zip"
    ahead.write_bytes(ars_export(newer, tuscany))
    try:
        upd.update_ars_legacy("hospitalizedAll", ahead, dry_run=True)
        raise AssertionError("un periodo nuovo ARS non va applicato come revisione")
    except upd.UpdateError:
        pass


def p2_file(year: int) -> bytes:
    """P2 di tutti i Comuni ricostruito dai conteggi pubblicati e dal bilancio già congelato."""
    site = json.loads(upd.SITE.read_text(encoding="utf-8"))["metrics"]
    lotto = json.loads((upd.SNAP / "istat-demography-lotto-a-2026-08.json").read_text(encoding="utf-8"))["p02"]["towns"]
    head = ["Codice comune", "Comune", "Popolazione al 1° gennaio - Totale", "Popolazione al 31 dicembre - Totale",
            "Immigrati da altro comune - Totale", "Emigrati per altro comune - Totale",
            "Immigrati dall'estero - Totale", "Emigrati per l'estero - Totale"]
    lines = [f"Bilancio demografico {year}", ";".join(head)]
    for row in site[upd.MOBILITY[0]]["rows"]:
        p02 = upd.probes_one(lotto[row["town"]], year)
        internal = [p["count"] for p in row["parts"]]
        foreign = [p["count"] for p in next(r for r in site[upd.MOBILITY[1]]["rows"] if r["code"] == row["code"])["parts"]]
        lines.append(";".join(map(str, [row["code"], row["town"], p02["populationJan1"], p02["populationDec31"], internal[0], internal[1], foreign[0], foreign[1]])))
    lines.append("048017;Firenze;360000;361000;9000;8000;7000;2000")
    lines.append("058091;Roma;2750000;2752000;30000;31000;20000;9000")
    return zipped(f"P2_{year}.csv", "\n".join(lines) + "\n")


def mobility_cases(tmp: Path) -> None:
    site = json.loads(upd.SITE.read_text(encoding="utf-8"))["metrics"]
    year = int(site[upd.MOBILITY[0]]["meta"]["year"])
    path = tmp / "p2.zip"
    path.write_bytes(p2_file(year))
    lines = upd.update_istat_mobility(year, path, dry_run=True).lines
    towns = [line for line in lines if "benchmark" not in line]
    bad = []
    for line in towns:
        label, change = line.split(": ", 1)
        old, new = (float(x) for x in change.split(" → "))
        if not math.isclose(old, new, rel_tol=0, abs_tol=1e-9):
            bad.append(line)
    assert not bad, f"i conteggi pubblicati devono ridare gli stessi tassi: {bad[:3]}"
    text = upd.composite_flow(upd.COMPOSITE.read_text(encoding="utf-8"), "Massarosa", year + 1, 500, 400)
    flows = json.loads(text)["raw"]["Massarosa"]["internalResidentialMobility"]
    assert flows[-1] == {"year": year + 1, "registeredIn": 500, "registeredOut": 400} and flows[-2]["year"] == year
    same = {"version": "x", "retrieved": "2026-11-07", "benchmarks": {"a": 1}}
    assert upd.keep_retrieved(same, dict(same, retrieved="2026-11-06"))["retrieved"] == "2026-11-06", "rigiro identico: data invariata"
    assert upd.keep_retrieved(dict(same, benchmarks={"a": 2}), dict(same, retrieved="2026-11-06"))["retrieved"] == "2026-11-07"
    assert upd.keep_retrieved(same, None)["retrieved"] == "2026-11-07"
    try:
        upd.composite_flow(text, "Massarosa", year + 3, 1, 1)
        raise AssertionError("anno non consecutivo accettato")
    except upd.UpdateError:
        pass


ASIA_HEAD = "DATAFLOW,FREQ,REF_AREA,DATA_TYPE,ECON_ACTIVITY_NACE_2007,PERS_EMPL_SIZE_CLASS,TIME_PERIOD,OBS_VALUE"


def asia_files(tmp: Path, extra_year: bool = False) -> int:
    """CSV SDMX ricostruiti dalle serie pubblicate (7 Comuni) più 7800 Comuni di riempimento."""
    site = json.loads(upd.SITE.read_text(encoding="utf-8"))["metrics"]
    years = site["localUnits"]["rows"][0]["series"]["years"]
    emp = {r["code"]: r["series"]["values"] for r in site["localEmployees"]["rows"]}
    micro = {r["code"]: r["value"] for r in site["microUnits"]["rows"]}
    year = years[-1] + (1 if extra_year else 0)
    lu_lines, emp_lines = [ASIA_HEAD], [ASIA_HEAD]
    micro_counts: dict[str, dict[str, int]] = {}
    totals = {"ITE1": 0, "IT": 0}
    for row in site["localUnits"]["rows"]:
        values = row["series"]["values"] + ([row["series"]["values"][-1] + 10] if extra_year else [])
        e = emp[row["code"]] + ([emp[row["code"]][-1] + 5] if extra_year else [])
        for y, v, w in zip(range(years[0], year + 1), values, e):
            lu_lines.append(f"x,A,{row['code']},LU,0010,TOTAL,{y},{v}")
            emp_lines.append(f"x,A,{row['code']},LUEMPDAA,0010,TOTAL,{y},{w}")
        total = values[-1]
        micro_counts[row["code"]] = {"TOTAL": total, "W0_9": round(micro[row["code"]] * total / 100)}
        totals["ITE1"] += total
    for i in range(7800):
        code = f"{900000 + i}"
        for y in range(years[0], year + 1):
            lu_lines.append(f"x,A,{code},LU,0010,TOTAL,{y},10")
            emp_lines.append(f"x,A,{code},LUEMPDAA,0010,TOTAL,{y},30")
    totals["IT"] = totals["ITE1"] + 7800 * 10
    for area, total in totals.items():
        micro_counts[area] = {"TOTAL": total, "W0_9": round(total * 0.94)}
    head = "DATAFLOW,FREQ,REF_AREA,DATA_TYPE,ECON_ACTIVITY_NACE_2007,PERS_EMPL_SIZE_CLASS,TIME_PERIOD,OBS_VALUE,OBS_STATUS"
    flow = "IT1:183_1163_DF_DICA_ASIAULP_TERRIFDATA_7(1.0)"
    line = lambda area, size: f"{flow},A,{area},LU,0010,{size},{year},{micro_counts[area][size]},"
    micro_lines = [head] + [line(a, s) for a in micro_counts for s in ("TOTAL", "W0_9")]
    for area in micro_counts:
        (tmp / f"micro-{area}.csv").write_text("\n".join([head, line(area, "TOTAL"), line(area, "W0_9")]) + "\n", encoding="utf-8")
    for name, lines in (("lu", lu_lines), ("emp", emp_lines), ("micro", micro_lines)):
        (tmp / f"{name}.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return year


def asia_cases(tmp: Path) -> None:
    year = asia_files(tmp)
    lines = upd.update_istat_asia(year, tmp, dry_run=True).lines
    towns = [line for line in lines if "benchmark" not in line and "Versilia" not in line]
    bad = [line for line in towns if not math.isclose(*(float(x) for x in line.split(": ", 1)[1].split(" → ")), rel_tol=0, abs_tol=0.006)]
    assert not bad, f"le serie pubblicate devono ridare gli stessi valori: {bad[:3]}"
    year = asia_files(tmp, extra_year=True)
    lines = upd.update_istat_asia(year, tmp, dry_run=True).lines
    assert any(line.startswith("  localUnits Massarosa:") for line in lines), "anno nuovo: valori comunali aggiornati"
    (tmp / "lu.csv").write_text("\n".join(l for l in (tmp / "lu.csv").read_text().splitlines() if ",046030," not in l or f",{year}," not in l) + "\n")
    try:
        upd.update_istat_asia(year, tmp, dry_run=True)
        raise AssertionError("Comune senza l'anno nuovo accettato")
    except upd.UpdateError:
        pass


AGCOM_CSV = "https://geo.agcom.it/arcgis/sharing/rest/content/items/" + "a" * 32 + "/data"


def agcom_files(tmp: Path, period: str, revision: str = "14/07/2026", drop: str | None = None) -> None:
    """report.js con un'edizione datata e CSV comunale: i 7 Comuni dai record pubblicati, più 7889 Comuni di riempimento."""
    native = json.loads((ROOT / agcom_sources.NATIVE).read_text(encoding="utf-8"))
    (tmp / "report.js").write_text(f'<h2>Consistenze rilevate al {period} (rev. del {revision})</h2><p>Dati Comunali <a href="{AGCOM_CSV}" target="_blank"><u>CSV</u></a></p>')
    header = ["c0", "c1", "comune", "pro_com"] + [f"c{i}" for i in range(4, 19)]
    lines = [";".join(header)]

    def line(code: str, name: str, raw: dict) -> str:
        cells = [""] * 19
        cells[2], cells[3] = name, code
        cells[13], cells[14], cells[15], cells[16], cells[18] = (raw[k] for k in ("famiglie_residenti", "famiglie_ftth", "famiglie_ftth_20m", "copertura_ftth_desi_pct", "copertura_ftth_20m_pct"))
        return ";".join(cells)

    for town in native["towns"]:
        if town["code"] != drop:
            lines.append(line(town["code"], town["town"], town["agcom"]["primaryOfficialCsv"]["raw"]))
    filler = dict(famiglie_residenti="1000", famiglie_ftth="800", famiglie_ftth_20m="700", copertura_ftth_desi_pct="80,0%", copertura_ftth_20m_pct="70,0%")
    for i in range(7889):
        lines.append(line(f"046{500 + i}" if i < 270 else f"{200000 + i}", f"Filler {i}", filler))
    (tmp / "comuni.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def agcom_cases(tmp: Path) -> None:
    published = json.loads((ROOT / agcom_sources.NATIVE).read_text(encoding="utf-8"))["agcomAudit"]["dataPeriod"]
    agcom_files(tmp, published)
    lines = upd.update_agcom_ftth(tmp, dry_run=True).lines
    towns = [line for line in lines if "benchmark" not in line and "Versilia" not in line]
    assert not towns, f"il CSV pubblicato deve ridare gli stessi valori comunali: {towns[:3]}"
    totals = [line for line in lines if "Versilia" in line]
    bad = [line for line in totals if not math.isclose(*(float(x) for x in line.split(": ", 1)[1].split(" → ")), rel_tol=1e-12)]
    assert not bad, f"aggregati Versilia diversi: {bad}"
    newer = min(datetime.strptime(published, "%d/%m/%Y").date() + timedelta(days=1), date.today()).strftime("%d/%m/%Y")
    agcom_files(tmp, newer, newer)
    assert upd.update_agcom_ftth(tmp, dry_run=True).lines, "edizione nuova: benchmark aggiornati"
    agcom_files(tmp, "31/03/2026")
    try:
        upd.update_agcom_ftth(tmp, dry_run=True)
        raise AssertionError("edizione precedente alla pubblicata accettata")
    except upd.UpdateError:
        pass
    agcom_files(tmp, newer, drop="046030")
    try:
        upd.update_agcom_ftth(tmp, dry_run=True)
        raise AssertionError("CSV senza un Comune della Versilia accettato")
    except upd.UpdateError:
        pass


def tourism_zip(tmp: Path, years: dict[int, int]) -> Path:
    """Archivio Istat sintetico dal pannello pubblicato più recente; `years` = anno → posti letto extra aggiunti a ogni Comune."""
    import zipfile
    from openpyxl import Workbook
    import acquire_a3_benchmark_istat_tourism_annual as capacity

    snap = upd.load(capacity.ROOT / capacity.latest_snapshot())
    wb = Workbook(); ws = wb.active; ws.title = "Capacità ricettiva"
    head = [[None] * 56 for _ in range(6)]
    head[2][54] = "TOTALE"; head[4][32] = "totale alberghi"; head[4][52] = "totale extra-alberghieri"
    head[5][0] = "Anno/Year"; head[5][7] = "Cod. Istat"
    for i in (33, 53, 55):
        head[5][i] = "Beds"
    for row in head:
        ws.append(row)
    for year, extra in sorted(years.items(), reverse=True):
        def line(code, region, province, label, hotel, other, structures):
            row = [None] * 56
            row[0], row[2], row[4], row[5], row[7] = year, region, province, label, code
            row[33], row[53], row[55], row[54] = hotel, other, hotel + other, structures
            ws.append(row)
        for code, region, hotel, other, _total, structures in snap["records"]:
            line(code, region, None, None, hotel, other + extra, structures)
        for province, region, hotel, other, _total, structures in snap["provinceTotals"]:
            n = sum(1 for r in snap["records"] if r[0][:3] == province)
            line(None, region, province, "TOTALE", hotel, other + extra * n, structures)
        nat = snap["officialNational"]
        line(None, None, None, None, nat["hotelBeds"], nat["otherBeds"] + extra * len(snap["records"]), nat["structures"])
    xlsx = tmp / "c.xlsx"; wb.save(xlsx)
    archive = tmp / "capacity.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.write(xlsx, "Capacità comunale 2002-2025.xlsx")
    return archive


def tourism_cases(tmp: Path) -> None:
    """Capacità ricettiva: anno pubblicato ricostruito identico; anno nuovo accettato con perimetro dichiarato; anno precedente rifiutato."""
    import acquire_a3_benchmark_istat_tourism_annual as capacity

    pub = int(capacity.latest_snapshot()[-9:-5]); new = pub + 1
    real_site, real_root = upd.SITE, upd.ROOT
    (tmp / "data/source-snapshots").mkdir(parents=True)
    upd.SITE, upd.ROOT = tmp / "data/site-data.json", tmp
    upd.SITE.write_text(real_site.read_text(encoding="utf-8"), encoding="utf-8")
    try:
        archive = tourism_zip(tmp, {new: 10, pub: 0, pub - 1: 0})
        changes = upd.update_istat_tourism(pub, archive, dry_run=True)
        assert changes.lines == [], changes.lines
        upd.update_istat_tourism(new, archive, dry_run=False)
        site = upd.load(upd.SITE)
        snap = upd.load(tmp / f"data/source-snapshots/a3-istat-tourism-capacity-benchmark-{new}.json")
        old = upd.load(real_root / capacity.latest_snapshot())
        beds = site["metrics"]["tourismBeds"]
        by_old = {r[0]: r for r in old["records"]}
        for row in beds["rows"]:
            assert row["value"] == by_old[row["code"]][4] + 10
        assert beds["meta"]["year"] == str(new) and beds["aggregate"]["value"] == sum(r["value"] for r in beds["rows"])
        assert beds["meta"]["benchmark"]["italy"] == old["officialNational"]["beds"] + 10 * len(old["records"])
        assert "non sono confrontabili" in snap["scope"]["note"] and "municipalBedsHistory" not in snap
        rate = site["metrics"]["tourismBedsPer1000"]
        assert rate["meta"]["sourceMeta"]["snapshot"].endswith(f"-{new}.json") and str(new) in rate["method"]["formula"]
        try:
            upd.update_istat_tourism(pub - 1, archive, dry_run=True)
            raise AssertionError("anno precedente al pubblicato accettato")
        except upd.UpdateError:
            pass
    finally:
        upd.SITE, upd.ROOT = real_site, real_root


def soil_workbook(tmp: Path, new: int, extra: float) -> Path:
    """Edizione ISPRA sintetica: anni pubblicati dallo snapshot corrente più l'anno `new` (+`extra` ha a ogni Comune)."""
    from openpyxl import Workbook
    import update_ispra_soil as soil

    snap = upd.load(soil.SNAPSHOT)
    wb = Workbook(); wb.remove(wb.active)
    head = ["pro_com", "nome_comune", "csuolo1", "csuolo2", "csuolo4", "csuolo8", "csuolo10"]
    for y in soil.stock_years(new):
        ws = wb.create_sheet(f"Comuni_{y}"); ws.append(head)
        ws.append([1001, "Agliè", 100, 900, 10, 0, 0])
        for town, code in soil.CODES.items():
            item = snap["landUse"]["municipalities"][town]
            area = item["municipalAreaHa"]
            r = item["rows"].get(str(y)) or item["rows"][str(new - 1)]
            c = snap["landUseChange"]["municipalities"][town]["rows"].get(str(y)) or {"netHa": 0, "grossHa": 0}
            ha = r["consumedHa"] + (extra if y == new else 0)
            ws.append([int(code), town, ha, area - ha, r["consumedPct"] if y != new else ha / area * 100,
                       extra if y == new else c["netHa"], extra if y == new else c["grossHa"]])
    ws = wb.create_sheet(f"Regioni_{new}"); ws.append(["cod_reg", "nome_regione", "csuolo1", "csuolo2", "csuolo4", "csuolo8"])
    for code in range(1, 21):
        ws.append([code, "Toscana" if code == 9 else f"R{code}", 1, 9, 6.5 if code == 9 else 5, 300 if code == 9 else 1])
    ws = wb.create_sheet(f"Nazionale_{new}"); ws.append(["cod_naz", "nome_nazione", "csuolo1", "csuolo2", "csuolo4", "csuolo8"])
    ws.append([0, "Italia", 1, 9, 7.25, 9000])
    path = tmp / "soil.xlsx"; wb.save(path)
    return path


def soil_cases(tmp: Path) -> None:
    """Consumo di suolo: anno nuovo accettato con serie, benchmark ufficiali e snapshot; anno già pubblicato rifiutato."""
    import update_ispra_soil as soil

    real_site, real_root, real_snap = upd.SITE, upd.ROOT, soil.SNAPSHOT
    pub = upd.load(real_snap)["landUse"]["years"][-1]; new = pub + 1
    (tmp / "data/source-snapshots").mkdir(parents=True)
    upd.SITE, upd.ROOT, soil.SNAPSHOT = tmp / "data/site-data.json", tmp, tmp / "data/source-snapshots/territorio.json"
    upd.SITE.write_text(real_site.read_text(encoding="utf-8"), encoding="utf-8")
    soil.SNAPSHOT.write_text(real_snap.read_text(encoding="utf-8"), encoding="utf-8")
    try:
        book = soil_workbook(tmp, new, 1.0)
        try:
            upd.update_ispra_soil(pub - 1, book, dry_run=True)
            raise AssertionError("anno precedente al pubblicato accettato")
        except upd.UpdateError:
            pass
        upd.update_ispra_soil(new, book, dry_run=False)
        snap, site = upd.load(soil.SNAPSHOT), upd.load(upd.SITE)
        old = upd.load(real_snap)
        assert snap["landUse"]["years"] == soil.stock_years(new) and snap["landUseChange"]["years"] == soil.change_years(new)
        for town in soil.TOWNS:
            a, b = old["landUse"]["municipalities"][town], snap["landUse"]["municipalities"][town]
            assert math.isclose(b["rows"][str(new)]["consumedHa"], a["rows"][str(pub)]["consumedHa"] + 1, abs_tol=1e-6)
            assert snap["landUseChange"]["municipalities"][town]["rows"][str(new)]["netHa"] == 1.0
        for key in ("protectedNaturalAreas", "reticulum", "roadNetworkProfile"):
            assert snap[key] == old[key], key
        bench = upd.load(tmp / f"data/source-snapshots/a3-ispra-soil-benchmark-{new}.json")
        assert bench["benchmarks"]["landUse"]["tuscany"] == 6.5 and bench["benchmarks"]["landUseChange"]["italy"] == 9000
        change = site["metrics"]["landUseChange"]
        assert change["meta"]["year"] == str(new) and all(r["value"] == 1.0 for r in change["rows"])
        assert change["meta"]["benchmark"]["sourceSnapshot"].endswith(f"-{new}.json")
        assert all(r["series"]["years"][-1] == new for r in change["rows"] if r.get("series"))
    finally:
        upd.SITE, upd.ROOT, soil.SNAPSHOT = real_site, real_root, real_snap


def aci_cases(tmp: Path) -> None:
    """Parco ACI: il foglio dell'edizione pubblicata, rietichettato come anno nuovo, ridà 7/7 gli stessi valori; anno pubblicato rifiutato."""
    import base64
    import acquire_a3_benchmark_aci_istat_annual as aci

    real_site, real_root = upd.SITE, upd.ROOT
    old = upd.load(aci.ROOT / aci.latest_snapshot())
    pub = old["referenceYear"]; new = pub + 1
    (tmp / "data/source-snapshots").mkdir(parents=True)
    upd.SITE, upd.ROOT = tmp / "data/site-data.json", tmp
    upd.SITE.write_text(real_site.read_text(encoding="utf-8"), encoding="utf-8")
    archive = tmp / f"Autoritratto{new}_Parco_veicolare.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr(f"Circolante_Copert_{new}.xlsx", base64.b64decode(old["source"]["workbookBase64"]))
    try:
        try:
            upd.update_aci_vehicles(pub, archive, dry_run=True)
            raise AssertionError("anno già pubblicato accettato")
        except upd.UpdateError:
            pass
        before = upd.load(upd.SITE)["metrics"]
        changes = upd.update_aci_vehicles(new, archive, dry_run=False)
        assert changes.lines == [], changes.lines
        site = upd.load(upd.SITE)["metrics"]
        snap = upd.load(tmp / f"data/source-snapshots/{aci.SNAPSHOT_PREFIX}{new}.json")
        assert snap["panelSha256"] == old["panelSha256"] and snap["benchmarks"]["motorization"]["italy"] == old["benchmarks"]["motorization"]["italy"]
        for key in ("motorization", "pollutingCars"):
            m = site[key]
            assert m["meta"]["year"] == str(new) and m["meta"]["benchmark"]["sourceSnapshot"].endswith(f"-{new}.json")
            assert math.isclose(m["aggregate"]["value"], before[key]["aggregate"]["value"], rel_tol=1e-12)
        assert str(new) in site["motorization"]["method"]["formula"] and "1° gennaio 2026" in site["motorization"]["method"]["formula"]
    finally:
        upd.SITE, upd.ROOT = real_site, real_root


def omi_cases(tmp: Path) -> None:
    """OMI: riga «Abitazioni civili NORMALE» al punto medio; semestre pubblicato rigiocato identico, altrimenti rifiuto."""
    import copy
    import update_omi as omi

    page = ("<p>Risultato interrogazione: Anno 2025 - Semestre 2 Provincia: LUCCA Comune: CAMAIORE Codice di zona: B2 "
            "Tipologia prevalente: Abitazioni civili Destinazione: Residenziale</p><table><tr><td>Abitazioni civili</td><td>NORMALE</td>"
            "<td>1550</td><td>2300</td><td>L</td><td>5,7</td><td>8</td><td>L</td></tr><tr><td>Box</td><td>NORMALE</td><td>700</td>"
            "<td>1050</td><td>L</td></tr></table>")
    z = omi.parse_result(page, "2025-S2")
    assert (z["sale"], z["rent"], z["rentRounded"], z["saleMin"], z["rentMax"]) == (1925.0, 6.85, 6.9, 1550.0, 8.0), z
    try:
        omi.parse_result(page.replace("Abitazioni civili</td>", "Ville</td>"), "2025-S2")
        raise AssertionError("zona senza abitazioni civili accettata")
    except omi.OmiError as error:
        assert "assente" in str(error)
    for bad in ("2026-S1",):
        try:
            omi.parse_result(page, bad)
            raise AssertionError("semestre diverso accettato")
        except omi.OmiError:
            pass
    assert omi.label_semester("2° semestre 2025") == "2025-S2" and omi.semester_label("2026-S1") == "1° semestre 2026"
    real_site, real_root = upd.SITE, upd.ROOT
    (tmp / "data/source-snapshots").mkdir(parents=True)
    upd.SITE, upd.ROOT = tmp / "data/site-data.json", tmp
    upd.SITE.write_text(real_site.read_text(encoding="utf-8"), encoding="utf-8")
    # Semestri relativi al catalogo corrente: il test resta valido a ogni aggiornamento.
    pub = omi.label_semester(upd.load(upd.SITE)["metrics"]["omiResidential"]["meta"]["year"])
    y, h = pub.split("-S")
    nxt = f"{y}-S2" if h == "1" else f"{int(y) + 1}-S1"
    prev = f"{y}-S1" if h == "2" else f"{int(y) - 1}-S2"
    base = {r["town"]: [dict(code=z["code"], sale=z["sale"], rent=z["rent"]) for z in r["zones"]]
            for r in upd.load(upd.SITE)["metrics"]["omiResidential"]["rows"]}
    bumped = {t: [dict(z, sale=z["sale"] + 100, rent=round(z["rent"] + 0.5, 1)) for z in zs] for t, zs in base.items()}
    # Locazione del catalogo arrotondata al decimo, zona fonte senza abitazioni civili: replay ammesso.
    base["Camaiore"][0].update(rent=base["Camaiore"][0]["rent"] - 0.05, rentRounded=base["Camaiore"][0]["rent"])
    base["Viareggio"].append(dict(code="R3", residential=False))
    bumped["Viareggio"].append(dict(code="R3", residential=False))
    try:
        for sem in (pub, prev):
            try:
                upd.update_omi_residential(sem, True, lambda p: base)
                raise AssertionError("semestre non successivo accettato")
            except upd.UpdateError:
                pass
        broken = copy.deepcopy(base); broken["Viareggio"][0]["sale"] += 1; broken["Seravezza"][0]["rent"] += 0.05
        try:
            upd.update_omi_residential(nxt, True, lambda p: broken if p == pub else bumped)
            raise AssertionError("replay diverso accettato")
        except upd.UpdateError as error:
            assert "Viareggio" in str(error) and "Seravezza" in str(error) and "Camaiore" not in str(error)
        vz = broken["Viareggio"][0]["code"]; sz = broken["Seravezza"][0]["code"]
        for wrong in ([f"Viareggio {vz}"], [f"Viareggio {vz}", f"Seravezza {sz}", "Camaiore"]):
            try:
                upd.update_omi_residential(nxt, True, lambda p: broken if p == pub else bumped, corrections=wrong)
                raise AssertionError("correzioni incomplete o superflue accettate")
            except upd.UpdateError:
                pass
        upd.update_omi_residential(nxt, True, lambda p: broken if p == pub else bumped,
                                   corrections=[f"Viareggio {vz}", f"Seravezza {sz}"])
        # Zonizzazione di Stazzema corretta dalla fonte: zone ricostruite con etichette della fonte.
        rezoned = copy.deepcopy(base); rezoned["Stazzema"] = [dict(code="B1", sale=875.0, rent=3.35, sourceLabel="B1/Centrale/STAZZEMA"),
                                                             dict(code="E7", sale=925.0, rent=3.35, sourceLabel="E7/Suburbana/PONTE STAZZEMESE")]
        rebumped = copy.deepcopy(bumped); rebumped["Stazzema"] = [dict(z, sale=z["sale"] + 10) for z in rezoned["Stazzema"]]
        try:
            upd.update_omi_residential(nxt, True, lambda p: rezoned if p == pub else rebumped)
            raise AssertionError("zonizzazione diversa accettata")
        except upd.UpdateError as error:
            assert "Stazzema" in str(error) and "fonte Stazzema E7" in str(error)
        upd.update_omi_residential(nxt, True, lambda p: rezoned if p == pub else rebumped, corrections=["Stazzema"])
        before = upd.load(upd.SITE)["metrics"]["omiResidential"]
        changes = upd.update_omi_residential(nxt, False, lambda p: rezoned if p == pub else rebumped, corrections=["Stazzema"])
        m = upd.load(upd.SITE)["metrics"]["omiResidential"]
        assert m["meta"]["year"] == omi.semester_label(nxt) and changes.lines
        staz = next(r for r in m["rows"] if r["town"] == "Stazzema")
        assert [(z["code"], z["label"], z["sale"]) for z in staz["zones"]] == [("B1", "Stazzema · centrale", 885.0), ("E7", "Ponte Stazzemese · suburbana", 935.0)]
        assert all(r["saleMean"] == next(b for b in before["rows"] if b["town"] == r["town"])["saleMean"] + 100 or r["town"] == "Stazzema"
                   for r in m["rows"])
        for r in m["rows"]:
            assert math.isclose(r["saleMean"], math.fsum(z["sale"] for z in r["zones"]) / len(r["zones"]), abs_tol=1e-12)
            assert r["value"] == r["saleMean"] == r["benchmarkValue"]
        snap = upd.load(tmp / f"data/source-snapshots/{omi.SNAPSHOT_PREFIX}{nxt}.json")
        assert snap["publishedReplayed"] == pub and set(snap["zones"]) == set(omi.TOWNS.values())
        assert list(snap["catalogCorrections"]) == ["Stazzema"] and "--correction 'Stazzema'" in snap["acquisitionEvidence"]["script"]
        assert any(z["code"] == "R3" and not z["residential"] for z in snap["zones"]["046033"])
        assert all(z["code"] != "R3" for r in m["rows"] for z in r["zones"] if r["town"] == "Viareggio")
    finally:
        upd.SITE, upd.ROOT = real_site, real_root


def bdi_branches_cases(tmp: Path) -> None:
    """Sportelli Banca d'Italia: serie 2018–2025 ricostruita, riconciliazione Istat 2022 obbligatoria, anno aperto rifiutato."""
    import bank_branches as bb

    real_site, real_root = upd.SITE, upd.ROOT
    (tmp / "data/source-snapshots").mkdir(parents=True, exist_ok=True)
    upd.SITE, upd.ROOT = tmp / "data/site-data.json", tmp
    upd.SITE.write_text(real_site.read_text(encoding="utf-8"), encoding="utf-8")
    bench = "data/source-snapshots/a3-istat-demography-benchmark-2026.json"
    (tmp / bench).write_text((real_root / bench).read_text(encoding="utf-8"), encoding="utf-8")
    cabs = {"046005": "24600", "046013": "70150", "046018": "70170", "046024": "70220", "046028": "70240", "046030": "70250", "046033": "24800"}
    head = "ID_INT;ID_SEDE;DATA_I_OPER;DATA_F_OPER;DATA_I_VAL;DATA_F_VAL;CAB_COM_ITA;DES_COM_ITA;STATO;TIPO_SEDE"

    def archive(istat: dict[str, int], italy_extra: int = 20500) -> bytes:
        lines = [head]
        for code, n in istat.items():
            for i in range(n + 1):  # una sede in più, chiusa a metà 2021: conta fino al 2020
                close = "9999-12-31" if i < n else "2021-06-30"
                lines.append(f"1;{code}{i};2000-01-01;{close};2000-01-01;9999-12-31;{cabs[code]};{bb.TOWNS[code]};86;001")
        lines.append(f"1;rapp;2000-01-01;9999-12-31;2000-01-01;9999-12-31;24800;VIAREGGIO;86;005")  # ufficio di rappresentanza
        lines.append(f"2;0460330;2000-01-01;9999-12-31;2000-01-01;9999-12-31;24800;VIAREGGIO;86;001")  # stesso ID_SEDE, altra banca
        lines += [f"9;x{i};2000-01-01;9999-12-31;2000-01-01;9999-12-31;13700;LUCCA;86;001" for i in range(italy_extra)]
        return zipped("2026-11-16_SUCCURSALI_BANCHE.csv", "\n".join(lines) + "\n")

    loc_head = "CAB_COMUNE;DEN_COMUNE;DEN_PROVINCIA;DEN_REGIONE;STATO;DATA_I_VAL;DATA_F_VAL"
    loc = [loc_head] + [f"{cabs[c]};{n};LUCCA;TOSCANA;86;1936-12-31;9999-12-31" for c, n in bb.TOWNS.items()]
    loc += [f"{13700 + i};T{i};X;TOSCANA;86;1936-12-31;9999-12-31" for i in range(270)]
    folder = tmp / "bdi"
    folder.mkdir(exist_ok=True)
    (folder / "localita.zip").write_bytes(zipped("LOCALITA.csv", "\n".join(loc) + "\n"))
    istat = dict(bb.ISTAT_2022)
    istat["046033"] -= 1  # la seconda banca con lo stesso ID_SEDE completa Viareggio: 24
    try:
        (folder / "succursali.zip").write_bytes(archive(istat))
        changes = upd.update_bdi_branches(2025, folder, dry_run=False)
        site = upd.load(upd.SITE)
        assert bb.METRIC not in site["metrics"], "l'indicatore entra in build, non nel catalogo canonico"
        snap = upd.load(tmp / f"{bb.SNAPSHOT_PREFIX}2025.json")
        assert snap["branches"]["046033"] == [25, 25, 25, 24, 24, 24, 24, 24] and snap["years"][0] == 2018, snap["branches"]["046033"]
        assert snap["qualityGate"]["istat2022"] == bb.ISTAT_2022 and snap["scopes"]["tuscany"] > 20000
        import materialize_bank_branches as mat
        real_mat_root = mat.ROOT
        try:
            mat.ROOT = tmp
            registry = upd.load(real_root / "data/source-registry.json")
            metric = mat.apply(site, registry)
        finally:
            mat.ROOT = real_mat_root
        via = next(r for r in metric["rows"] if r["code"] == "046033")
        pop = next(r for r in site["metrics"]["population"]["rows"] if r["code"] == "046033")["value"]
        assert abs(via["value"] - 24 / pop * 1000) < 1e-12 and via["series"]["years"][-1] == 2025
        theme = site["themes"]["economia"]
        assert theme["metrics"].count(bb.METRIC) == 1 and next(s for s in theme["sections"] if s["key"] == "credito")["metrics"] == [bb.METRIC]
        assert registry["metricOverrides"][bb.METRIC]["profile"] == mat.PROFILE and registry["expectedMetricCount"] == len(site["metrics"])
        assert any("Viareggio" in line for line in changes.lines)
        assert not upd.update_bdi_branches(2025, folder, dry_run=True).lines, "rigiro identico: nessuna differenza"
        for bad, year in ((dict(istat, **{"046030": 2}), 2025), (istat, 2026)):
            (folder / "succursali.zip").write_bytes(archive(bad))
            try:
                upd.update_bdi_branches(year, folder, dry_run=True)
            except upd.UpdateError:
                pass
            else:
                raise AssertionError(f"sportelli accettati: {year}")
    finally:
        upd.SITE, upd.ROOT = real_site, real_root


def opencivitas_needs_cases(tmp: Path) -> None:
    """Fabbisogni standard OpenCivitas: annualità 2023 riconciliata con la sonda, aggregati sui valutabili, valori diversi o annualità assente rifiutati."""
    import io as _io
    from openpyxl import Workbook
    import opencivitas_needs as oc
    import materialize_opencivitas_needs as mat

    real_site, real_root = upd.SITE, upd.ROOT
    (tmp / "data/source-snapshots").mkdir(parents=True, exist_ok=True)
    upd.SITE, upd.ROOT = tmp / "data/site-data.json", tmp
    upd.SITE.write_text(real_site.read_text(encoding="utf-8"), encoding="utf-8")
    folder = tmp / "oc"
    (folder / "pages").mkdir(parents=True, exist_ok=True)
    (folder / "pages/3.html").write_text(
        '<a href="/portale/documents/20118/0/2023_Ind_TOT_01_IT.csv/1086db31-bf42">t</a>'
        '<a href="/portale/documents/20118/0/2022_Ind_TOT_01_IT.csv/aa11">v</a>'
        '<a href="/portale/documents/20118/0/Metadati_Enti_2023_IT.xlsx/9af2749a">e</a>', encoding="utf-8")
    wb = Workbook(); ws = wb.active
    ws.append(["USERNAME", "TIPOLOGIA_ENTE", "ENTE", "REGIONE_DES", "COMUNE_ISTAT_COD"])
    for code, user in oc.TOWNS.items():
        ws.append([user, "COMUNE", f"C{code}", "TOSCANA", code])
    for i in range(260):
        ws.append([f"TS{i}", "COMUNE", f"T{i}", "TOSCANA", f"09{i:04d}"])
    for i in range(6300):
        ws.append([f"IT{i}", "COMUNE", f"I{i}", "VENETO", f"05{i:04d}"])
    buf = _io.BytesIO(); wb.save(buf)
    (folder / "enti.xlsx").write_bytes(buf.getvalue())

    def it(x: float) -> str:
        return repr(x).replace(".", ",")

    def csv_bytes(probe: dict) -> bytes:
        lines = ["USERNAME;Indicatore/Determinante;Valore;Anomalia;Privacy"]
        for code, user in oc.TOWNS.items():
            v = probe[code]
            pop = 10000
            for field, value in (("SPESA_STORICA", v["spesaStorica"]), ("FST_RIPROPORZIONATO_BI", v["spesaStandard"]),
                                 ("SPESA_STORICA_PROAB", v["spesaStorica"] / pop), ("FST_RIPROPORZIONATO_BI_PROAB", v["spesaStandard"] / pop),
                                 ("DIFF_OUT_PERC_TOT", v["serviceGapPct"]), ("POSIZIONE_SPESA_PERC_TOT", 5), ("POSIZIONE_OUTPUT_PERC_TOT", 5),
                                 ("FL_NO_VALUTABILE", 0)):
                lines.append(f"{user};{field};{it(value)};;")
        for prefix, n, spesa in (("TS", 260, 110.0), ("IT", 6300, 100.0)):
            for i in range(n):
                lines += [f"{prefix}{i};SPESA_STORICA;{it(spesa)};;", f"{prefix}{i};FST_RIPROPORZIONATO_BI;100;;",
                          f"{prefix}{i};DIFF_OUT_PERC_TOT;{'10' if prefix == 'TS' else '0'};;", f"{prefix}{i};FL_NO_VALUTABILE;{'1' if i == 0 else '0'};;"]
        return ("\n".join(lines) + "\n").encode("utf-8")

    try:
        (folder / "totale.csv").write_bytes(csv_bytes(oc.PROBE_2023))
        changes = upd.update_opencivitas_needs(None, folder, dry_run=False)
        site = upd.load(upd.SITE)
        assert not set(oc.METRICS) & set(site["metrics"]), "gli indicatori entrano in build, non nel catalogo canonico"
        snap = upd.load(tmp / f"{oc.SNAPSHOT_PREFIX}2023.json")
        assert snap["year"] == 2023 and snap["availableYears"] == [2022, 2023] and snap["towns"]["046018"]["population"] == 10000
        assert snap["scopes"]["tuscany"]["evaluable"] == 266, snap["scopes"]["tuscany"]
        real_mat_root = mat.ROOT
        try:
            mat.ROOT = tmp
            registry = upd.load(real_root / "data/source-registry.json")
            metrics = mat.apply(site, registry)
        finally:
            mat.ROOT = real_mat_root
        spend, serv = metrics[oc.SPENDING], metrics[oc.SERVICE]
        fdm = next(r for r in spend["rows"] if r["code"] == "046013")
        assert abs(fdm["value"] - (23349412.38 / 10590362.97 - 1) * 100) < 1e-9 and fdm["formatted"].startswith("+120,")
        mas = next(r for r in serv["rows"] if r["code"] == "046018")
        assert mas["value"] == -6.115557831 and mas["formatted"] == "−6,1%"
        towns = snap["towns"]
        exp = sum(t["serviceGapPct"] * t["spesaStandard"] for t in towns.values()) / sum(t["spesaStandard"] for t in towns.values())
        assert abs(serv["aggregate"]["value"] - exp) < 1e-9
        tus = snap["scopes"]["tuscany"]
        assert abs(spend["meta"]["benchmark"]["tuscany"] - spending_gap_check(tus)) < 1e-9
        theme = site["themes"]["bilanci"]
        assert next(s for s in theme["sections"] if s["key"] == "fabbisogni-standard")["metrics"] == list(oc.METRICS)
        assert all(registry["metricOverrides"][k]["profile"] == mat.PROFILE for k in oc.METRICS) and registry["expectedMetricCount"] == len(site["metrics"])
        assert any("Massarosa" in line for line in changes.lines)
        assert not upd.update_opencivitas_needs(2023, folder, dry_run=True).lines, "rigiro identico: nessuna differenza"
        bad = {k: dict(v) for k, v in oc.PROBE_2023.items()}
        bad["046030"]["serviceGapPct"] = 3.0
        for probe, year in ((bad, 2023), (oc.PROBE_2023, 2024)):
            (folder / "totale.csv").write_bytes(csv_bytes(probe))
            try:
                upd.update_opencivitas_needs(year, folder, dry_run=True)
            except upd.UpdateError:
                pass
            else:
                raise AssertionError(f"fabbisogni accettati: {year}")
    finally:
        upd.SITE, upd.ROOT = real_site, real_root


def spending_gap_check(scope: dict) -> float:
    return (scope["spesaStorica"] / scope["spesaStandard"] - 1) * 100


def aci_vehicles_history_cases() -> None:
    """Serie ACI: foglio «AV per comune», province riempite in avanti, arrotondamento come il pubblicato, ultimo anno vincolato."""
    import io as _io
    from openpyxl import Workbook
    import vehicles_history as vh

    def archive(year: int, shift: int = 0) -> bytes:
        # Dal 2024 il foglio è «4 AV per Comune» e ha la colonna REGIONE in testa.
        lead = ["TOSCANA"] if year >= 2024 else []
        wb = Workbook(); ws = wb.active; ws.title = "4 AV per Comune " if year >= 2024 else "AV per comune "
        ws.append([f"Autovetture distinte per comune. Anno {year}"])
        ws.append(["REGIONE"] * bool(lead) + ["PROVINCIA", "COMUNE", "EURO 0", "EURO 1", "EURO 2", "EURO 3", "EURO 4", "EURO 5", "EURO 6", "Non contemplato", "Non definito", "Totale "])
        ws.append(lead + ["LUCCA", "ALTOPASCIO", 1, 1, 1, 1, 1, 1, 1, None, None, 7])
        for i, name in enumerate(vh.TOWNS.values()):
            ws.append([None] * len(lead) + [None, name, 100 + i, 50, 50, 50 + shift, 300, 300, 1000 + year, None, 2, 1852 + i + year + shift])
        ws.append(lead + ["MASSA-CARRARA", "MASSAROSA", 9, 9, 9, 9, 9, 9, 9, None, None, 63])
        b = _io.BytesIO(); wb.save(b)
        z = _io.BytesIO()
        with zipfile.ZipFile(z, "w") as f:
            f.writestr(f"Parco/Circolante_Copert_{year}.xlsx", b.getvalue())
            f.writestr(f"Parco/Parco_veicolare_{year}.xlsx", b"x")
        return z.getvalue()

    archives = {vh.BASE + p: archive(y) for y, p in vh.ARCHIVES.items()}
    population = {c: {y: 20000 + 100 * i for y in range(2019, 2027)} for i, c in enumerate(vh.TOWNS)}
    from decimal import Decimal
    def expect(code: str, i: int, year: int):
        total = 1852 + i + year
        return (vh.round1(Decimal(total) / Decimal(population[code][year + 1]) * 1000), vh.round1(Decimal(100 + i + 150) / Decimal(total) * 100))
    current = {"motorization": {c: expect(c, i, 2025)[0] for i, c in enumerate(vh.TOWNS)},
               "pollutingCars": {c: expect(c, i, 2025)[1] for i, c in enumerate(vh.TOWNS)}}
    snap = vh.build_snapshot(archives.__getitem__, population, current)
    assert snap["years"] == [2018, 2019, 2020, 2022, 2023, 2024, 2025] and snap["missingYears"] == [2021]
    assert snap["series"]["motorization"]["046018"][0] == expect("046018", 2, 2018)[0]
    assert snap["towns"]["046018"]["2019"]["total"] == 1852 + 2 + 2019, "Massarosa di Massa-Carrara ignorata"
    assert snap["towns"]["046018"]["2024"]["total"] == 1852 + 2 + 2024, "foglio «4 AV per Comune» con REGIONE non letto"
    metrics = {k: {"rows": [{"town": n.title(), "code": c, "value": current[k][c]} for c, n in vh.TOWNS.items()], "meta": {}, "method": {"caveat": "X."}} for k in current}
    vh.apply(metrics, snap, vh.SNAPSHOT)
    assert metrics["pollutingCars"]["rows"][0]["series"]["years"][-1] == 2025 and "2021" in metrics["motorization"]["method"]["caveat"]
    bad = {k: dict(v) for k, v in current.items()}; bad["pollutingCars"]["046030"] += 0.1
    try:
        vh.build_snapshot(archives.__getitem__, population, bad)
    except vh.VehiclesError:
        pass
    else:
        raise AssertionError("ultimo anno diverso dal pubblicato accettato")


def siope_cash_benchmarks_cases() -> None:
    """Cassa SIOPE: Comuni toscani in entrambi i flussi, residenti POSAS dell'anno dopo, 7/7 e soglia del 90%."""
    import io as _io
    import siope_cash_benchmarks as cb

    codes = [f"046{i:03d}" for i in range(1, 281)]
    towns = ["046005", "046013", "046018", "046024", "046028", "046030", "046033"]
    def posas() -> bytes:
        lines = ["Popolazione 2026", "Codice comune;Comune;Età;Totale maschi;Totale femmine;Totale"]
        lines += [f"{c};X;999;0;0;{1000 + i}" for i, c in enumerate(codes)] + ["001001;Torino;999;0;0;99999"]
        b = _io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("POSAS_2026.csv", "\n".join(lines))
        return b.getvalue()
    residents = {c: 1000 + i for i, c in enumerate(codes)}
    def parser(blob: bytes, movement: str):
        drop = set(codes[-20:]) if blob == b"few" else set()
        rows = {c: {"total": (3.0 if movement == "entrata" else 2.0) * residents[c], "population": residents[c]} for c in codes if c not in drop}
        return rows, {"municipalities": len(rows)}
    published = {"cashReceiptsPerResident": {c: 3.0 for c in towns}, "cashBalancePerResident": {c: 1.0 for c in towns}}
    snap = cb.build_snapshot(2025, lambda u: posas() if "posas" in u else b"ok", parser, {"entrata": "E", "spesa": "S"}, published, {c: residents[c] for c in towns})
    t = snap["benchmarks"]["cashReceiptsPerResident"]["tuscany"]
    assert t["value"] == 3.0 and t["municipalities"] == 280 and snap["benchmarks"]["cashBalancePerResident"]["tuscany"]["value"] == 1.0
    assert snap["benchmarks"]["cashReceiptsPerResident"]["italy"]["value"] is None
    wrong = {**published, "cashBalancePerResident": {**published["cashBalancePerResident"], "046030": 1.5}}
    snap = cb.build_snapshot(2025, lambda u: posas() if "posas" in u else b"ok", parser, {"entrata": "E", "spesa": "S"}, wrong, {c: residents[c] for c in towns})
    assert snap["benchmarks"]["cashBalancePerResident"]["tuscany"]["value"] is None and snap["benchmarks"]["cashReceiptsPerResident"]["tuscany"]["value"] == 3.0
    try:
        cb.build_snapshot(2025, lambda u: posas() if "posas" in u else b"ok", parser, {"entrata": "E", "spesa": "S"}, published, {**{c: residents[c] for c in towns}, "046018": 1})
    except cb.CashBenchmarkError:
        pass
    else:
        raise AssertionError("denominatore diverso dal pubblicato accettato")


def irpef_benchmarks_cases() -> None:
    """Addizionale IRPEF: elenco MEF di tutti i Comuni, stessa regola dei valori comunali, media pesata per residenti, 7/7 e 90%."""
    import csv
    import io as _io
    import irpef_benchmarks as ib

    def r(aliquota, fascia, n=1):
        return {("ALIQUOTA" if n == 1 else f"ALIQUOTA_{n}"): aliquota, ("FASCIA" if n == 1 else f"FASCIA_{n}"): fascia}
    flat = {**r(",8", "Aliquota unica"), "IMPORTO_ESENTE": "0"}
    camaiore = {**r("0", "Esenzione per redditi imponibili fino a euro 15.000,00"), **r("0,35", "Applicabile a scaglione di reddito fino a euro 15.000,00", 2),
                **r(",6", "Applicabile a scaglione di reddito da euro 15.000,01 fino ad euro 28.000,00", 3),
                **r(",7", "Applicabile a scaglione di reddito da euro 28.000,01 fino a euro 50.000,00", 4),
                **r(",8", "Applicabile a scaglione di reddito oltre euro 50.000,00", 5), "IMPORTO_ESENTE": "15000"}
    assert [ib.amount(ib.rule(camaiore), n) for n in ib.SCENARIOS] == [82.5, 144.5, 284.5]
    loose = {**r("0", "Esenzione per redditi imponibili fino a euro 12.000,00"), **r(",5", "Applicabile a redditi da 0 a 15000", 2),
             **r(",8", "Applicabile a redditi oltre 15000", 3), "IMPORTO_ESENTE": "12000"}
    assert ib.amount(ib.rule(loose), 20000) == 15000 * 0.005 + 5000 * 0.008
    agordo = {**r("0,63", "Applicabile a FINO A 15.000,00"), **r(",76", "Applicabile a DA 15.001,00 A 28.000,00", 2),
              **r(",79", "Applicabile a DAL 28.001,00 A 50.000,00", 3), **r(",8", "Applicabile a OLTRE 50.000,00", 4), "IMPORTO_ESENTE": "0"}
    assert ib.amount(ib.rule(agordo), 30000) == round(15000 * 0.0063 + 13000 * 0.0076 + 2000 * 0.0079, 2)
    worded = {**r("0,6", "Applicabile a redditi fino a € 15.000,00"), **r(",7", "Applicabile a redditi oltre € 15.000,00 e fino a € 28.000,00", 2),
              **r(",75", "Applicabile a redditi imponibili tra € 28.000,01 e € 50.000,00", 3), **r("1,2", "Applicabile a scaglione di reddito da euro 50.000,01", 4), "IMPORTO_ESENTE": "0"}
    assert ib.amount(ib.rule(worded), 50000) == round(15000 * 0.006 + 13000 * 0.007 + 22000 * 0.0075, 2)
    assert ib.rule(worded)["brackets"][-1] == {"upTo": None, "ratePercent": 1.2}
    none = {**r("0*", ""), "IMPORTO_ESENTE": "0"}
    assert ib.rule(none)["notInstituted"] and ib.amount(ib.rule(none), 50000) == 0.0
    category = {**r("0", "Esenzione per REDDITI DA LAVORO DIPENDENTE E/O PENSIONI PARI A €25.000,00"), **r(",8", "Aliquota unica", 2), "IMPORTO_ESENTE": "0"}
    assert ib.amount(ib.rule(category), 30000) == 240.0
    for bad in ({**r(",5", "Applicabile a scaglione di reddito fino a euro 15.000,00"), **r(",8", "Applicabile a scaglione di reddito oltre euro 28.000,00", 2)},
                {**r(",8", "Applicabile agli scaglioni IRPEF statali")}, {**r("1,6", "Aliquota unica")}):
        try:
            ib.rule(bad)
        except ib.Unreadable:
            pass
        else:
            raise AssertionError(f"disciplina ambigua accettata {bad}")
    try:
        ib.amount(ib.rule(category), 20000)
    except ib.Unreadable:
        pass
    else:
        raise AssertionError("esenzione per categoria fino allo scenario accettata")

    towns = {"046005": camaiore, "046013": flat, "046018": flat, "046024": flat, "046028": flat, "046030": flat, "046033": flat}
    tuscany = list(towns) + [f"046{i:03d}" for i in range(100, 373)]
    others = [f"{100 + i // 1000:03d}{i % 1000:03d}" for i in range(7600)]
    cat = {c: f"{chr(65 + i // 1000)}{i % 1000:03d}" for i, c in enumerate(tuscany + others)}
    residents = {c: 1000 + i for i, c in enumerate(tuscany + others)}
    fields = ["CODICE_CATASTALE", "COMUNE", "PR"] + [f for n in range(1, 13) for f in (("ALIQUOTA", "FASCIA") if n == 1 else (f"ALIQUOTA_{n}", f"FASCIA_{n}"))] + ["FLAG_NUOVA", "IMPORTO_ESENTE"]
    def mef(unreadable=0, mismatch=False):
        out = _io.StringIO()
        w = csv.DictWriter(out, fieldnames=fields, delimiter=";")
        w.writeheader()
        for i, c in enumerate(tuscany + others):
            row = towns.get(c, category if c in tuscany[7:17] else flat)
            if mismatch and c == "046018":
                row = {**r(",7", "Aliquota unica"), "IMPORTO_ESENTE": "0"}
            if c in others[len(others) - unreadable:]:
                row = r(",8", "Applicabile agli scaglioni IRPEF statali")
            w.writerow({"CODICE_CATASTALE": cat[c], "COMUNE": "X", "PR": "XX", "FLAG_NUOVA": "1", **row})
        return out.getvalue().encode("cp1252")
    def istat():
        lines = ["Codice Regione;Codice Comune formato alfanumerico;Denominazione;Codice Catastale del comune"]
        lines += [f"{'09' if c in tuscany else '01'};{c};X;{cat[c]}" for c in tuscany + others]
        return "\n".join(lines).encode("cp1252")
    def posas():
        lines = ["Popolazione 2026", "Codice comune;Comune;Età;Totale maschi;Totale femmine;Totale"]
        lines += [f"{c};X;999;0;0;{n}" for c, n in residents.items()]
        b = _io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("POSAS_2026.csv", "\n".join(lines))
        return b.getvalue()
    published = {c: [82.5, 144.5, 284.5] if c == "046005" else [160.0, 240.0, 400.0] for c in towns}
    def fetch(**kw):
        return lambda u: posas() if "posas" in u else istat() if "istat.it" in u else mef(**kw)
    snap = ib.build_snapshot(2025, fetch(), published)
    t20, t30 = snap["benchmarks"]["20000"]["tuscany"], snap["benchmarks"]["30000"]["tuscany"]
    pop = {c: residents[c] for c in tuscany if c not in tuscany[7:17]}
    expected = (82.5 * residents["046005"] + 160 * (sum(pop.values()) - residents["046005"])) / sum(pop.values())
    assert math.isclose(t20["value"], expected, rel_tol=0, abs_tol=1e-9) and t20["municipalities"] == 270 and t20["excluded"] == {"esenzione per categorie fino allo scenario": 10}
    assert t30["municipalities"] == 280 and snap["qualityGate"]["publicReconciliation"] == "7/7"
    assert snap["benchmarks"]["50000"]["italy"]["municipalities"] == 7880 and snap["towns"]["046005"]["cadastral"] == cat["046005"]
    snap = ib.build_snapshot(2025, fetch(mismatch=True), published)
    assert snap["blocked"] and snap["benchmarks"]["30000"]["italy"]["value"] is None
    snap = ib.build_snapshot(2025, fetch(unreadable=1500), published)
    assert snap["benchmarks"]["30000"]["italy"]["value"] is None and "copertura" in snap["benchmarks"]["30000"]["italy"]["reason"]
    assert snap["benchmarks"]["30000"]["tuscany"]["value"] is not None


def imu_benchmark_cases() -> None:
    """IMU seconda casa vuota: «a disposizione» se prevista per la A/2 e senza requisiti particolari, altrimenti «Altri fabbricati»."""
    import imu_benchmarks as imb

    head = ("Prospetto aliquote IMU - Comune di PROVA ID Prospetto 19705 riferito all'anno 2026 "
            "Comune oggetto di fusione/incorporazione che applica aliquote differenziate nei preesistenti comuni: NO ")
    base = "Altri fabbricati (fabbricati diversi dall'abitazione principale e dai fabbricati appartenenti al gruppo 1,06% catastale D) "
    disposal = ("Altri fabbricati (fabbricati diversi Abitazione a disposizione 1,14% dall'abitazione principale e dai fabbricati "
                "- Abitazioni non locate e non concesse in comodato appartenenti al gruppo catastale D) ")
    rented = "Altri fabbricati Abitazione locata o in comodato 0,76% - Ulteriori condizioni (non rinvenibili) "
    assert imb.second_home_rate(head + base) == (1.06, "Altri fabbricati")
    # Pietrasanta e Cecina: la riga «a disposizione» vale anche se la riga successiva ha condizioni proprie.
    assert imb.second_home_rate(head + base + disposal + rented) == (1.14, "Abitazione a disposizione")
    # Arezzo, Fiesole: riga riservata a proprietari particolari; Firenzuola: inagibili → resta «Altri fabbricati».
    for extra in ("- Requisiti del soggetto passivo: Portatore di handicap grave ", "- Fabbricati divenuti inagibili: calamità "):
        assert imb.second_home_rate(head + base + disposal.replace("gruppo catastale D) ", "gruppo catastale D) " + extra)) == (1.06, "Altri fabbricati"), extra
    # Riga limitata a categorie senza A/2.
    assert imb.second_home_rate(head + base + disposal + "Categoria catastale: - A/1 Abitazioni di tipo signorile ")[0] in (1.14, 1.06)
    only_a1 = disposal.replace("appartenenti al gruppo catastale D) ", "appartenenti al gruppo catastale D) Categoria catastale: - A/1 Signorile ")
    assert imb.second_home_rate(head + base + only_a1) == (1.06, "Altri fabbricati")
    # Ambigui: due righe «a disposizione» diverse, Comune fuso con aliquote differenziate, nessuna voce.
    assert imb.second_home_rate(head + base + disposal + disposal.replace("1,14%", "0,46%"))[0] is None
    assert imb.second_home_rate(head.replace("comuni: NO", "comuni: SI") + base)[0] is None
    assert imb.second_home_rate(head)[0] is None
    # Scelta del prospetto: ultimo dell'anno pubblicato entro il 28/10, altrimenti l'anno precedente.
    def page(rows):
        cells = "".join(f'<tr><td>{n}</td><td>01-01-2026</td><td>{pub}</td><td><a href="download_lib.php?key=k{n}&nome={n}_DIMUNIC-x.pdf">PDF</a></td></tr>'
                        for n, pub in rows)
        return f"<table>{cells}</table>".encode()
    pdfs = {"k1": head + base, "k2": head.replace("19705", "20001") + base + disposal, "k3": head.replace("19705", "20002") + base.replace("1,06", "0,96"),
            "k9": head.replace("2026", "2025") + base.replace("1,06", "1,01")}
    def fetch_for(rows26, rows25):
        def fetch(url):
            if "nuova_imu/risultato.htm" in url:
                return page(rows26 if "anno=2026" in url else rows25)
            return pdfs[re.search(r"key=(k\d+)", url).group(1)].encode()
        return fetch
    text = lambda raw: raw.decode()
    r = imb.town_rate("G628", 2026, fetch_for([(1, "13-01-2026"), (2, "19-08-2026"), (3, "05-11-2026")], []), text)
    assert (r["status"], r["ratePercent"], r["prospetto"], r["carriedFrom"]) == ("ok", 1.14, "20001", None), r
    r = imb.town_rate("G628", 2026, fetch_for([(3, "05-11-2026")], [(9, "20-02-2025")]), text)
    assert (r["ratePercent"], r["year"], r["carriedFrom"]) == (1.01, 2025, 2025), r
    assert imb.town_rate("G628", 2026, fetch_for([], []), text)["status"] == "missing"
    asked = []

    class Stop(Exception):
        pass

    def recording(url):
        asked.append(url)
        if len(asked) == 2:
            raise Stop
        return b""
    try:
        imb.build_snapshot(2026, recording, text)
    except Stop:
        pass
    assert asked[1] == imb.ib.POSAS_URL.format(year=2026), "residenti al 1° gennaio dell'anno: quelli dell'anno dopo non sono pubblicati"

    # Italia in quattro gruppi di regioni: l'unione pretende gruppi completi, stesse fonti e Comuni disgiunti.
    import copy
    src = {"istat": {"url": "i", "sha256": "a"}, "posas": {"url": "p", "sha256": "b"}}
    def part(name, towns):
        rows = {k: {"status": "ok", "ratePercent": rate, "residents": res} for k, (rate, res) in towns.items()}
        snap = imb._summary(2026, name, rows, copy.deepcopy(src))
        snap["regions"] = sorted(imb.ITALY_GROUPS[name])
        return snap
    versilia = {k: (1.06, 1000) for k in imb.TOWNS}
    parts = {"italia-1": part("italia-1", {"001001": (1.06, 3000), "022001": (0, 0)}), "italia-2": part("italia-2", {"015146": (1.14, 1000)}),
             "italia-3": part("italia-3", versilia), "italia-4": part("italia-4", {"063049": (1.06, 2000), "063050": (0.96, 0)})}
    parts["italia-1"]["towns"]["022001"] = {"status": "missing", "residents": 500}  # Trento: IMIS, non IMU
    assert "versilia" not in parts["italia-1"] and parts["italia-1"]["qualityGate"]["status"] == "PASS"
    it = imb.combine(2026, parts)
    assert it["excluded"]["codes"] == ["022001"] and it["excluded"]["residents"] == 500 and "022001" not in it["towns"]
    assert it["scope"] == "italia" and it["benchmark"]["municipalitiesTotal"] == 11 and it["qualityGate"]["status"] == "PASS"
    assert it["benchmark"]["value"] == round((1060 * 12000 + 1140 * 1000) / 13000, 2) and set(it["versilia"]) == set(imb.TOWNS)
    for broken, why in ((lambda p: p.pop("italia-4"), "mancanti"),
                        (lambda p: p["italia-2"]["sources"]["posas"].update(sha256="c"), "diversi"),
                        (lambda p: p["italia-4"]["towns"].update({"001001": {"status": "ok", "ratePercent": 1.0, "residents": 1}}), "più gruppi"),
                        (lambda p: p["italia-1"].update(regions=["01"]), "regioni"),
                        (lambda p: p["italia-1"]["towns"]["022001"].update(status="ok", ratePercent=0.79), "imposta propria")):
        bad = copy.deepcopy(parts)
        broken(bad)
        try:
            imb.combine(2026, bad)
        except imb.ImuBenchmarkError as error:
            assert why in str(error), error
        else:
            raise AssertionError(f"unione Italia accettata: {why}")
    assert set(imb.SCOPES) == {"toscana", *imb.ITALY_GROUPS} and imb.WORKERS <= 8
    # Un Comune che blocca un thread non ferma la corsa: allo scadere resta fuori con il motivo.
    import threading as _th
    gate = _th.Event()
    def slow(code):
        if code == "X2":
            gate.wait(30)
        return {"status": "ok", "ratePercent": 1.0}
    log = []
    got = imb.read_all(["X1", "X2", "X3"], slow, 1.5, log.append)
    gate.set()
    assert [g["status"] for g in got] == ["ok", "error", "ok"] and "tempo" in got[1]["reason"] and "non letti" in log[-1], (got, log)

    # Ripresa: si tengono gli esiti definitivi della corsa precedente dello stesso gruppo, si rileggono solo gli errori;
    # con anno, ambito o elenchi diversi non si riprende nulla.
    src = {"istat": {"url": "u", "sha256": "a"}, "posas": {"url": "p", "sha256": "b"}}
    prev = {"year": 2026, "scope": "italia-2", "sources": src, "towns": {
        "015146": {"status": "ok", "ratePercent": 1.06}, "015002": {"status": "missing"},
        "015003": {"status": "ambiguous"}, "015004": {"status": "error", "reason": "timed out"}}}
    assert sorted(imb.resumable(prev, 2026, "italia-2", src)) == ["015002", "015003", "015146"]
    assert imb.resumable(prev, 2026, "italia-3", src) == {} and imb.resumable(prev, 2025, "italia-2", src) == {}
    assert imb.resumable(prev, 2026, "italia-2", {**src, "posas": {"url": "p", "sha256": "c"}}) == {}
    assert imb.resumable(None, 2026, "italia-2", src) == {}

    # Elenchi dallo snapshot precedente (lettura fuori dalla CI): nessuno scaricamento Istat/POSAS, stesse impronte.
    full = {"year": 2026, "scope": "italia-2", "sources": src, "towns": {
        k: {**v, "catastale": f"Z{i}", "residents": 100 + i} for i, (k, v) in enumerate(prev["towns"].items()) if v["status"] != "error"}}
    def no_net(url):
        raise AssertionError(f"scaricamento inatteso: {url}")
    snap = imb.build_snapshot(2026, no_net, lambda raw: "", scope="italia-2", previous=full, reuse_lists=True)
    assert snap["sources"] == src and len(snap["towns"]) == 3 and snap["towns"]["015146"]["residents"] == 100, snap
    for bad in (None, {**full, "scope": "italia-3"}):
        try:
            imb.build_snapshot(2026, no_net, lambda raw: "", scope="italia-2", previous=bad, reuse_lists=True)
            raise AssertionError("elenchi senza snapshot del gruppo accettati")
        except imb.ImuBenchmarkError:
            pass


def pharmacy_history_cases() -> None:
    """Farmacie: sedi univoche valide al 31/12 dagli intervalli; 2025 = pubblicato; 2024 = file di fine 2024 se online."""
    import pharmacy_history as ph

    head = "cod_farmacia;descrizione;cod_comune;codice_tipologia;data_inizio_validita;data_fine_validita"
    def csv_rows(extra=()):
        lines = [head]
        for i, c in enumerate(ph.TOWNS):
            lines.append(f"{100 + i};A;{c};1;01/01/2005;-")
            lines.append(f"{200 + i};B;{c};1;01/03/2013;-")
            lines.append(f"{200 + i};B vecchio titolare;{c};1;01/01/2005;28/02/2013")  # stessa sede, una sola volta
        lines.append(f"300;Nuova 2022;{ph.TOWNS[0]};2;01/06/2022;-")
        lines.append(f"301;Chiusa 2020;{ph.TOWNS[6]};1;01/01/2005;30/06/2020")
        lines.append("999;Altrove;047016;1;01/01/2005;-")
        lines.extend(extra)
        return "\n".join(lines).encode("utf-8")
    page = b'<a href="/sites/default/files/opendata/FRM_FARMA_5_20261122.csv">CSV</a>'
    fetch = lambda url: page if url == ph.DATASET else csv_rows()
    published = {c: 2 for c in ph.TOWNS} | {ph.TOWNS[0]: 3}
    snap = ph.build_snapshot(fetch, published, lambda url: None)
    assert snap["counts"][ph.TOWNS[0]] == [2, 2, 2, 3, 3, 3, 3] and snap["counts"][ph.TOWNS[6]] == [3, 2, 2, 2, 2, 2, 2], snap["counts"]
    assert snap["crossCheck"] is None and snap["sourceUrl"].endswith("FRM_FARMA_5_20261122.csv")
    assert ph.build_snapshot(fetch, published, lambda url: csv_rows())["crossCheck"]["status"] == "PASS"
    for bad_published, bad_check in (({**published, ph.TOWNS[3]: 5}, lambda url: None),
                                     (published, lambda url: csv_rows([f"400;Solo nel 2024;{ph.TOWNS[2]};1;01/01/2024;-"]))):
        try:
            ph.build_snapshot(fetch, bad_published, bad_check)
        except ph.PharmacyError:
            pass
        else:
            raise AssertionError("2025 o 2024 non vincolati")
    try:
        ph.current_stamp(page + b' FRM_FARMA_5_20261121.csv')
    except ph.PharmacyError:
        pass
    else:
        raise AssertionError("file corrente ambiguo accettato")
    pops = {"years": list(range(2019, 2027)), "values": [1000] * 8}
    metrics = {ph.METRIC: {"meta": {"year": "2025"}, "method": {}, "rows": [
                   {"code": c, "town": c, "value": round(published[c] / 1000 * 1000, 2)} for c in ph.TOWNS]},
               "population": {"rows": [{"code": c, "series": pops} for c in ph.TOWNS]}}
    ph.apply(metrics, snap, ph.SNAPSHOT)
    assert metrics[ph.METRIC]["rows"][0]["series"] == {"years": list(ph.YEARS), "values": [2.0, 2.0, 2.0, 3.0, 3.0, 3.0, 3.0]}
    metrics[ph.METRIC]["rows"][1]["value"] = 9.0
    try:
        ph.apply(metrics, snap, ph.SNAPSHOT)
    except ph.PharmacyError:
        pass
    else:
        raise AssertionError("ultimo anno della serie non vincolato al valore pubblicato")


def infancy_history_cases() -> None:
    """Prima infanzia: posti / bambini 3-36 mesi per anno educativo; celle vuote fermano la serie; ultimo anno vincolato."""
    import infancy_history as ih

    def csv_year(start, blank=None, header="Totale Ricettività potenziale"):
        kids = "Totale 3-36 mesi" if start == 2024 else "Popolazione 3-36 mesi"  # intestazione degli anni precedenti
        lines = [f"Anno educativo;CODICE ISTAT;Zone;{kids};Totale servizi;Totale Ricettività Nidi;{header}"]
        for i, c in enumerate(ih.TOWNS):
            if c == "046028":  # Seravezza senza servizi: tutto vuoto, posti zero
                lines.append(f"{start}-{(start + 1) % 100:02d};{int(c)};Versilia;{200 + i};;;")
                continue
            cap = "" if blank == c else str(50 + i + start - 2020)
            lines.append(f"{start}-{(start + 1) % 100:02d};{int(c)};Versilia;{200 + i};2;{cap};{cap}")
        lines.append(f"{start}-{(start + 1) % 100:02d};;Toscana;59000;1000;28000;28000")
        return "\n".join(lines).encode("cp1252")
    def fetch_for(stop):
        def fetch(url):
            start = next(s for s, u in ih.FILES.items() if u == url)
            return csv_year(start, blank="046030" if start == stop else None)
        return fetch
    current = {c: {"potentialCapacity": 0 if c == "046028" else 54 + i, "children3to36Months": 200 + i} for i, c in enumerate(ih.TOWNS)}
    snap = ih.build_snapshot(fetch_for(2019), current)
    assert snap["schoolYears"] == ["2020/21", "2021/22", "2022/23", "2023/24", "2024/25"] and snap["stoppedAt"]["schoolYear"] == "2019/20"
    assert snap["series"]["046005"][0] == 50 / 200 * 100 and snap["series"]["046033"][-1] == 60 / 206 * 100
    assert snap["series"]["046028"] == [0.0] * 5 and snap["noServiceCells"]["2020/21"] == ["046028"]
    for bad in ({**current, "046018": {"potentialCapacity": 1, "children3to36Months": 202}},):
        try:
            ih.build_snapshot(fetch_for(2019), bad)
        except ih.InfancyError:
            pass
        else:
            raise AssertionError("ultimo anno non vincolato ai componenti pubblicati")
    try:
        ih.build_snapshot(fetch_for(2024), current)
    except ih.InfancyError:
        pass
    else:
        raise AssertionError("anno corrente con cella vuota accettato")
    # file più vecchi senza codice Istat: riga comunale riconosciuta dal nome del Comune
    names = {c: n for n, c in ih.NAMES.items()}
    def fetch_names(url):
        start = next(s for s, u in ih.FILES.items() if u == url)
        body = csv_year(start).decode("cp1252")
        if start > 2022:
            return body.encode("cp1252")
        lines = body.split("\n")
        out = [lines[0].replace("CODICE ISTAT", "Comune")]
        for line in lines[1:]:
            cells = line.split(";")
            cells[1] = names[cells[1].zfill(6)].title() if cells[1] else ""
            out.append(";".join(cells))
        return "\n".join(out).encode("cp1252")
    snap = ih.build_snapshot(fetch_names, current)
    assert snap["schoolYears"][0] == "2014/15" and snap["stoppedAt"] is None
    assert snap["townKey"]["2022/23"] == "nome del Comune" and snap["townKey"]["2023/24"] == "codice Istat"
    assert snap["series"]["046005"][0] == (50 - 6) / 200 * 100 and snap["years"] == snap["schoolYears"]
    # 2022/23 con i bambini 3-36 mesi stimati («Pop 3-36 mesi», decimali): la serie si ferma lì
    def fetch_estimated(url):
        start = next(s for s, u in ih.FILES.items() if u == url)
        body = csv_year(start).decode("cp1252")
        return (body.replace("Popolazione 3-36 mesi", "Pop 3-36 mesi") if start == 2022 else body).encode("cp1252")
    snap = ih.build_snapshot(fetch_estimated, current)
    assert snap["schoolYears"] == ["2023/24", "2024/25"] and "stimati" in snap["stoppedAt"]["reason"]


def lotto5_history_cases() -> None:
    """Lotto 5: fasce d'età POSAS, sedi scolastiche MIM e RSA con ultimo anno vincolato al pubblicato."""
    import posas_history as po
    import rsa_history as rh
    import school_sites_history as sh

    # POSAS: due Comuni toscani extra e un Comune lombardo; 2026 vincolato ai conteggi pubblicati
    def posas_zip(year, shift=0, plain_total=True):
        head = ["Codice comune", "Comune", "Età"] + (["Totale"] if plain_total else []) + ["Totale maschi", "Totale femmine"]
        lines = [f"Popolazione residente al 1° gennaio {year}", ";".join(head)]
        for code in po.TOWNS + ("048017", "015146"):
            tot = 0
            for age in (5, 17, 25, 40, 55, 70, 82, 90):
                n = 10 + int(code[-2:]) + age + shift
                tot += n
                lines.append(";".join([code, "X", str(age)] + ([str(n)] if plain_total else []) + [str(n // 2), str(n - n // 2)]))
            lines.append(";".join([code, "X", "999"] + ([str(tot)] if plain_total else []) + [str(tot // 2), str(tot - tot // 2)]))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr(f"POSAS_{year}.csv", "\n".join(lines + ["", "Fonte: Istat, nota a piè di tabella"]))
        return buf.getvalue()
    expected = {c: [10 + int(c[-2:]) + a for a in (5, 17, 25, 40, 55, 70, 82, 90)] for c in po.TOWNS}
    published = {c: dict(zip(po.BANDS, v)) for c, v in expected.items()}
    snap = po.build_snapshot(lambda u: posas_zip(int(re.search(r"_(\d{4})_", u).group(1)), plain_total=int(re.search(r"_(\d{4})_", u).group(1)) > 2020), published)
    assert snap["counts"]["046005"]["2019"] == expected["046005"] and snap["files"]["2026"]["municipalities"] == {"tuscany": 8, "italy": 9}
    assert snap["residents"]["italy"]["2024"] == sum(sum(10 + int(c[-2:]) + a for a in (5, 17, 25, 40, 55, 70, 82, 90)) for c in po.TOWNS + ("048017", "015146"))
    assert set(snap["provinces"]["2026"]) == {"046", "048", "015"}
    try:
        po.build_snapshot(lambda u: posas_zip(int(re.search(r"_(\d{4})_", u).group(1)), shift=1), published)
    except po.PosasError:
        pass
    else:
        raise AssertionError("POSAS 2026 diverso dal pubblicato accettato")
    metric = {"meta": {"year": "2026"}, "method": {}, "rows": [
        {"town": c, "code": c, "value": expected[c][2] / sum(expected[c]) * 100,
         "parts": [{"label": b, "selectorLabel": b.replace("-", "–"), "value": n / sum(expected[c]) * 100, "count": n} for b, n in zip(po.BANDS, expected[c])]}
        for c in po.TOWNS]}
    po.apply({"ageDistribution": metric}, snap, po.SNAPSHOT)
    row = metric["rows"][0]
    assert row["series"] == row["componentSeries"]["part-2"] and row["series"]["years"] == list(range(2019, 2027))

    # sedi scolastiche: anni da 2015/16, anno pubblicato con impronta e conteggi del file pubblicato
    towns = {"046005": "CAMAIORE", "046033": "VIAREGGIO"}
    def registry(year, extra=0):
        rows = ["ANNOSCOLASTICO;REGIONE;PROVINCIA;CODICESCUOLA;DESCRIZIONECOMUNE"]
        for i in range(3 + (year - 2015) // 4):
            rows.append(f"{sh.tag(year)};TOSCANA;LUCCA;LU{year}C{i};CAMAIORE")
        for i in range(5 + extra):
            rows.append(f"{sh.tag(year)};TOSCANA;LUCCA;LU{year}V{i};VIAREGGIO")
        rows.append(f"{sh.tag(year)};TOSCANA;FIRENZE;FI{year}X;FIRENZE")
        rows.append(f"{sh.tag(year)};LOMBARDIA;MILANO;MI{year}X;MILANO")
        return "\n".join(rows).encode()
    students = {"archives": {sh.school_year(y): {"registry_state": {"url": f"{sh.LEAF}SCUANAGRAFESTAT{sh.tag(y)}{y + 1}0831.csv"}} for y in range(2015, 2025)}}
    catalog = b"x SCUANAGRAFESTAT20252620250901.csv SCUANAGRAFESTAT20262720260901.csv"
    body26 = registry(2026)
    published = {"schoolYear": "2026/27", "sourceFile": "SCUANAGRAFESTAT20262720260901.csv", "sourceUrl": sh.LEAF + "leaf/SCUANAGRAFESTAT20262720260901.csv",
                 "sha256": hashlib.sha256(body26).hexdigest(), "municipal": {"046005": 5, "046033": 5}, "tuscany": 11, "italy": 12, "rule": "r"}
    posas = {"provinces": {"2026": {"046": {"total": 100000, "municipalities": 35}, "048": {"total": 900000, "municipalities": 41},
                                    "015": {"total": 3000000, "municipalities": 133}, "021": {"total": 50000, "municipalities": 116}}},
             "residents": {"tuscany": {"2026": 1000000}}}
    def fetch(url):
        year = int(re.search(r"STAT(\d{4})", url).group(1))
        return body26 if year == 2026 else registry(year)
    history, bench = sh.build_snapshots(fetch, catalog, students, published, towns, posas)
    assert history["years"][0] == "2015/16" and history["counts"]["046005"][0] == 3 and history["counts"]["046005"][-1] == 5
    assert bench["tuscany"]["per1000"] == 11 / 1000000 * 1000 and bench["italy"]["residents"] == 4000000 and bench["italy"]["municipalities"] == 209
    assert bench["tuscany"]["meanPerMunicipality"] == 11 / 76
    for wrong in ({**published, "tuscany": 10}, {**published, "sha256": "0" * 64}):
        try:
            sh.build_snapshots(fetch, catalog, students, wrong, towns, posas)
        except sh.SchoolSitesError:
            pass
        else:
            raise AssertionError("anno pubblicato diverso accettato")

    # RSA: date «A 18/03/2022» ricondotta alla data, altre celle illeggibili rifiutate
    rows = [["Firenze", rh.KIND, "RSA X", "IMPRESA", "A 18/03/2022", 1], ["Camaiore", rh.KIND, "RSA Y", None, "09/03/2022", 2]]
    assert rh.repair_dates(rows) == [["Firenze", rh.KIND, "RSA X", "IMPRESA", "A 18/03/2022", 1]] and rows[0][4] == "18/03/2022"
    try:
        rh.repair_dates([["Firenze", rh.KIND, "RSA X", "I", "2022", 1]])
    except rh.RsaHistoryError:
        pass
    else:
        raise AssertionError("data illeggibile accettata")


def social_spending_history_cases() -> None:
    """Spesa sociale per area (Tavola Istat 10a): righe in maiuscolo, 2022 vincolato al pubblicato, ancore Italia del report."""
    import social_spending_history as ss
    from openpyxl import Workbook

    vals = [20.0, 10.0, 1.0, 30.0, 4.0, 15.0, 20.0]
    def workbook(italy_label, tweak=0.0):
        wb = Workbook()
        a = wb.active
        a.title = "Tav. 1.1 Comuni"
        b = wb.create_sheet("Tav. 1.2 Province e regioni")
        def head(ws, labels):
            ws.append(labels + [2021] + [None] * 6 + [2022] + [None] * 6)
            ws.append([None] * len(labels) + list(ss.AREAS) * 2)
        head(a, ["Ripartizione", "Codice comune Istat", "Comune"])
        for code in ss.TOWNS:
            a.append(["Centro", code, "X"] + vals + [vals[0] + tweak] + vals[1:])
        head(b, ["Ripartizione", "Codice regione", "Regione", "Provincia"])
        b.append(["Centro", "09", "Toscana", "Lucca"] + [50.0] * 14)
        b.append(["Centro", "09", "Toscana", "TOTALE"] + vals * 2)
        b.append(["Nord-ovest", "01", "Piemonte", "TOTALE"] + [9.0] * 14)
        b.append(italy_label + [v + 1 if i == 0 else v - 1 / 6 for i, v in enumerate(vals)] * 2)
        out = io.BytesIO()
        wb.save(out)
        return out.getvalue()
    published = {code: vals for code in ss.TOWNS}
    for label in (["", "", "", "TOTALE ITALIA"], ["ITALIA", "", "", ""]):
        snap = ss.build_snapshot(lambda u: workbook(label), published, 2022)
        assert snap["years"] == [2021, 2022] and snap["benchmark"]["tuscany"] == vals and snap["benchmark"]["italy"][0] == 21.0
    try:
        ss.build_snapshot(lambda u: workbook(["", "", "", "TOTALE ITALIA"], tweak=0.5), {c: [vals[0] + 0.5] + vals[1:] for c in ss.TOWNS}, 2022)
    except ss.SocialSpendingError:
        pass
    else:
        raise AssertionError("quote che non sommano a 100 accettate")
    try:
        ss.build_snapshot(lambda u: workbook(["", "", "", "TOTALE ITALIA"]), {c: [vals[0] + 1] + vals[1:] for c in ss.TOWNS}, 2022)
    except ss.SocialSpendingError:
        pass
    else:
        raise AssertionError("2022 diverso dal pubblicato accettato")

    # Snapshot acquisito dal bot: Italia 2022 contro il report Istat «La spesa dei comuni per i servizi sociali, anno 2022»
    # (settembre 2025), trascritto a parte: 37,3 / 27,5 / 0,3 / 14,8 / 5,1 / 9,0 / 6,0.
    bench = json.loads((ROOT / ss.BENCHMARK.format(year=2022)).read_text(encoding="utf-8"))
    assert [round(v, 1) for v in bench["italy"]] == [37.3, 27.5, 0.3, 14.8, 5.1, 9.0, 6.0], bench["italy"]
    series = json.loads((ROOT / ss.SNAPSHOT).read_text(encoding="utf-8"))
    assert series["years"] == list(range(2014, 2023)) and sorted(series["towns"]) == sorted(ss.TOWNS)


def asia_micro_units_history_cases() -> None:
    """Micro unità: SDMX ASIA-UL per i 7 Comuni, totali = unità locali pubblicate, ultima quota = pubblicata."""
    import micro_units_history as mu

    head = "DATAFLOW,FREQ,REF_AREA,DATA_TYPE,ECON_ACTIVITY_NACE_2007,PERS_EMPL_SIZE_CLASS,TIME_PERIOD,OBS_VALUE,OBS_STATUS"
    totals = {c: {y: 1000 + 10 * i + y - 2018 for y in range(2018, 2025)} for i, c in enumerate(mu.TOWNS)}
    def body(drop=False):
        lines = [head]
        for c in mu.TOWNS:
            for y in range(2018, 2025):
                if drop and c == "046030" and y == 2020:
                    continue
                lines.append(f"IT1:{mu.FLOW}(1.0),A,{c},LU,0010,TOTAL,{y},{totals[c][y]},")
                lines.append(f"IT1:{mu.FLOW}(1.0),A,{c},LU,0010,W0_9,{y},{totals[c][y] - 50},")
        return "\n".join(lines).encode()
    current = {c: round((totals[c][2024] - 50) / totals[c][2024] * 100, 2) for c in mu.TOWNS}
    urls = []
    snap = mu.build_snapshot(lambda u: urls.append(u) or body(), current, totals, 2024)
    assert "046005+046013" in urls[0] and "startPeriod=2018&endPeriod=2024" in urls[0]
    assert snap["years"] == list(range(2018, 2025)) and snap["series"]["046018"][0] == round(970 / 1020 * 100, 2)
    for wrong, fetch in (({**totals, "046033": {**totals["046033"], 2019: 1}}, lambda u: body()), (totals, lambda u: body(drop=True))):
        try:
            mu.build_snapshot(fetch, current, wrong, 2024)
        except mu.MicroUnitsError:
            pass
        else:
            raise AssertionError("totale diverso dalle unità locali pubblicate o anno mancante accettato")


def mim_students_history_cases() -> None:
    """Serie MIM: anagrafe di ciascun anno, statali e paritarie, primaria e secondaria; ultimo anno vincolato al pubblicato."""
    import school_history as sh

    def csv_(head, rows):
        return ("\n".join([";".join(head)] + [";".join(map(str, r)) for r in rows])).encode()

    def fetch(url: str) -> bytes:
        name = url.rsplit("/", 1)[1]
        start = int(__import__("re").search(r"(20\d\d)\d\d20", name).group(1))
        shift = start - 2015
        if name.startswith("SCUANAGRAFE"):
            private = "PAR" in name[:16]
            rows = [(f"{'P' if private else 'S'}{i}", "TOSCANA", "LUCCA", n) for i, n in enumerate(sh.TOWNS.values())]
            rows.append((f"{'P' if private else 'S'}X", "TOSCANA", "MASSA-CARRARA", "MASSAROSA"))
            if start == 2017:
                assert name.endswith("20170901.csv"), name
            return csv_(["CODICESCUOLA", "REGIONE", "PROVINCIA", "DESCRIZIONECOMUNE"], rows)
        private = "PAR" in name
        p = "P" if private else "S"
        if name.startswith("ALUCORSOINDCLA"):
            rows = [(f"{p}{i}", "SCUOLA PRIMARIA", 10 + i + shift, 10, 1) for i in range(7)]
            rows += [(f"{p}{i}", "SCUOLA SECONDARIA I GRADO", 5, 5, 1) for i in range(7)]
            rows += [(f"{p}{i}", "SCUOLA INFANZIA", 99, 99, 9) for i in range(7)] + [(f"{p}X", "SCUOLA PRIMARIA", 99, 99, 9)]
            return csv_(["CODICESCUOLA", "ORDINESCUOLA", "ALUNNIMASCHI", "ALUNNIFEMMINE", "CLASSI"], rows)
        rows = [(f"{p}{i}", "SCUOLA PRIMARIA", "TEMPO PIENO", 4 + i, 4) for i in range(7)]
        rows += [(f"{p}{i}", "SCUOLA PRIMARIA", "27 ORE", 6 + shift, 6) for i in range(7)]
        rows += [(f"{p}{i}", "SCUOLA SECONDARIA I GRADO", "TEMPO PIENO", 50, 50) for i in range(7)]
        return csv_(["CODICESCUOLA", "ORDINESCUOLA", "TEMPOSCUOLA", "ALUNNIMASCHI", "ALUNNIFEMMINE"], rows)

    def counts(i, start):
        shift = start - 2015
        students = 2 * ((10 + i + shift) + 10 + 10)
        return students, students / 4, 100 * (2 * (8 + i)) / (2 * (8 + i + 12 + shift))
    current = {k: {c: counts(i, 2024)[j] for i, c in enumerate(sh.TOWNS)} for j, k in enumerate(sh.KEYS)}
    snap = sh.build_snapshot(fetch, current, 2024)
    assert snap["schoolYears"][0] == "2015/16" and snap["schoolYears"][-1] == "2024/25" and len(snap["schoolYears"]) == 10
    assert snap["towns"]["046018"]["2018/19"]["students"] == counts(2, 2018)[0], "Massarosa di Massa-Carrara e infanzia escluse"
    assert snap["archives"]["2017/18"]["registry_state"]["url"].endswith("SCUANAGRAFESTAT20171820170901.csv")
    metrics = {k: {"rows": [{"town": n.title(), "code": c, "value": current[k][c]} for c, n in sh.TOWNS.items()], "meta": {}, "method": {"caveat": "X."}} for k in sh.KEYS}
    sh.apply(metrics, snap, sh.SNAPSHOT)
    assert metrics["primaryFullTimeShare"]["rows"][2]["series"]["years"][0] == "2015/16"
    bad = {k: dict(v) for k, v in current.items()}; bad["studentsPerClass"]["046030"] += 0.01
    try:
        sh.build_snapshot(fetch, bad, 2024)
    except sh.SchoolError:
        pass
    else:
        raise AssertionError("ultimo anno diverso dal pubblicato accettato")


def income_distribution_benchmark_cases() -> None:
    """Confronto fasce di reddito: Comuni con classe intermedia oscurata esclusi, copertura dichiarata, soglia 90%."""
    import io as _io
    import zipfile as _zip
    import income_distribution_benchmark as db
    import income_distribution_history as idh

    bands = ["minore o uguale a zero euro", "da 0 a 10000 euro", "da 10000 a 15000 euro", "da 15000 a 26000 euro", "da 26000 a 55000 euro",
             "da 55000 a 75000 euro", "da 75000 a 120000 euro", "oltre 120000 euro"]
    head = ["Anno di imposta", "Codice Istat Comune", "Denominazione Comune", "Numero contribuenti"] + [f"Reddito complessivo {b} - Frequenza" for b in bands]

    def archive(extra: list[list[str]]) -> bytes:
        lines = [";".join(head)]
        for code, name in idh.TOWNS.items():
            lines.append(";".join(["2024", str(int(code)), name, "1000", "10", "300", "200", "300", "150", "20", "15", "5"]))
        lines += [";".join(r) for r in extra]
        buf = _io.BytesIO()
        with _zip.ZipFile(buf, "w") as z:
            z.writestr("redditi_2024.csv", "\n".join(lines))
        return buf.getvalue()

    published = {code: [51.0, 30.0, 15.0, 4.0] for code in idh.TOWNS}
    other = ["2024", "48017", "Firenze", "5000", "0", "1000", "1000", "1000", "1500", "500", "", "0"]  # classe intermedia oscurata: escluso
    rome = ["2024", "58091", "Roma", "100", "", "50", "0", "0", "50", "0", "0", ""]  # solo estreme oscurate: incluso
    snap = db.build_snapshot(archive([other, rome]), "u", 2024, published)
    t, i = snap["benchmarks"]["tuscany"], snap["benchmarks"]["italy"]
    assert t["municipalities"] == 7 and t["municipalitiesTotal"] == 8 and t["shares"] is None and "90%" in t["reason"], t
    assert i["municipalities"] == 8 and abs(i["coverageShare"] - 7100 / 12100) < 1e-12 and i["shares"] is None
    snap = db.build_snapshot(archive([rome]), "u", 2024, published)
    assert snap["benchmarks"]["tuscany"]["shares"] == [51.0, 30.0, 15.0, 4.0]
    assert abs(snap["benchmarks"]["italy"]["shares"][0] - (3570 + 50) / 7100 * 100) < 1e-9
    try:
        db.build_snapshot(archive([]), "u", 2024, {**published, "046033": [50.0, 30.0, 16.0, 4.0]})
    except db.DistributionBenchmarkError:
        pass
    else:
        raise AssertionError("quota comunale diversa dal pubblicato accettata")
    metric = {"meta": {"year": "2024"}, "rows": [{"parts": [{"label": "Fino a 15.000 €"}]}]}
    db.apply(metric, snap, "p")
    assert metric["meta"]["benchmark"]["tuscany"] == 51.0 and metric["meta"]["benchmark"]["part"] == "Fino a 15.000 €"


def income_distribution_history_cases() -> None:
    """Fasce di reddito: otto classi MEF in quattro fasce; oscurate ammesse solo le estreme; ultimo anno = pubblicato."""
    import io as _io
    import zipfile as _zip
    import income_distribution_history as idh

    def archive(year: int) -> bytes:
        zero = "minore di zero euro" if year == 2014 else "minore o uguale a zero euro"
        bands = [zero, "da 0 a 10000 euro", "da 10000 a 15000 euro", "da 15000 a 26000 euro", "da 26000 a 55000 euro",
                 "da 55000 a 75000 euro", "da 75000 a 120000 euro", "oltre 120000 euro"]
        head = ["Anno di imposta", "Codice Istat Comune", "Denominazione Comune"] + [f"Reddito complessivo {b} - Frequenza" for b in bands]
        lines = [";".join(head)]
        for code, name in idh.TOWNS.items():
            cells = ["10", "300", "200", "300", "150", "20", "15", "5"]
            if code == "046030" and year == 2024:
                cells[0] = cells[7] = ""  # estreme oscurate: ammesso
            if code == "046013" and year == 2015:
                cells[5] = ""  # classe intermedia oscurata: n.d.
            lines.append(";".join([str(year), str(int(code)), name] + cells))
        if year < 2013:
            lines = ["Anno;Comune"]  # formato sconosciuto: la serie si ferma
        buf = _io.BytesIO()
        with _zip.ZipFile(buf, "w") as z:
            z.writestr(f"redditi_{year}.csv", "\n".join(lines))
        return buf.getvalue()

    def fetch(url: str) -> bytes:
        return archive(int(url.rsplit("_", 1)[1].split(".")[0]))

    shares = [510 / 1000 * 100, 30.0, 15.0, 4.0]
    staz = [500 / 985 * 100, 300 / 985 * 100, 150 / 985 * 100, 35 / 985 * 100]
    published = {c: (staz if c == "046030" else shares) for c in idh.TOWNS}
    snap = idh.build_snapshot(fetch, published, 2024)
    assert snap["years"] == list(range(2013, 2025)) and snap["stoppedAt"].startswith("2012"), (snap["years"], snap["stoppedAt"])
    assert snap["towns"]["046013"]["2015"]["shares"] is None and snap["series"]["046013"][0][2] is None
    assert snap["towns"]["046030"]["2024"]["masked"] == ["le0", "over120k"]
    metric = {idh.METRIC: {"meta": {"year": "2024"}, "method": {},
                           "rows": [{"town": n, "code": c, "parts": [{"label": str(i), "value": v} for i, v in enumerate(published[c])]} for c, n in idh.TOWNS.items()]}}
    idh.apply(metric, snap, idh.SNAPSHOT)
    row = metric[idh.METRIC]["rows"][1]
    assert row["series"] == row["componentSeries"]["part-0"] and 2015 not in row["series"]["years"] and None not in row["series"]["values"]
    assert "Forte dei Marmi 2015" in metric[idh.METRIC]["method"]["historyNote"]
    bad = dict(published); bad["046005"] = [50.0, 30.0, 15.0, 5.0]
    try:
        idh.build_snapshot(fetch, bad, 2024)
    except idh.IncomeDistributionError:
        pass
    else:
        raise AssertionError("ultimo anno diverso dal pubblicato accettato")


def omi_history_cases() -> None:
    """OMI: per Comune solo semestri consecutivi con le stesse zone; semestre pubblicato = valori di zona."""
    import omi_history as oh

    published = {"B1": {"sale": 1625.0, "rent": 6.0}, "R1": {"sale": 1000.0, "rent": 4.0}}
    sems = ["2026-S1", "2025-S2", "2025-S1", "2024-S2", "2024-S1"]
    def codes(sem: str) -> list[str]:
        return ["B1", "R1"] if sem >= "2025-S1" else ["B1", "B2", "R1"]  # zone ridisegnate nel 2025-S1
    def reader(sem: str) -> list[dict]:
        k = sems.index(sem)
        return [{"code": "B1", "residential": True, "sale": 1625.0 - 25 * k, "rent": 6.0},
                {"code": "R1", "residential": True, "sale": 1000.0, "rent": 4.0 - 0.1 * k}]
    points, stop = oh.town_series(reader, codes, sems, published, "2026-S1")
    assert [p["semester"] for p in points] == ["2025-S1", "2025-S2", "2026-S1"] and stop.startswith("2024-S2"), (points, stop)
    assert points[0]["saleMean"] == (1575.0 + 1000.0) / 2
    try:
        oh.town_series(reader, codes, sems, {**published, "R1": {"sale": 1001.0, "rent": 4.0}}, "2026-S1")
    except oh.OmiHistoryError:
        pass
    else:
        raise AssertionError("semestre pubblicato diverso accettato")
    with_x = lambda sem: reader(sem) + [{"code": "X9", "residential": False}]  # noqa: E731  zona senza riga residenziale
    points, _ = oh.town_series(with_x, lambda sem: sorted(codes(sem) + ["X9"]), sems, published, "2026-S1")
    assert [p["semester"] for p in points] == ["2025-S1", "2025-S2", "2026-S1"] and points[-1]["allZones"] == ["B1", "R1", "X9"]
    no_res = lambda sem: [dict(z, residential=(z["code"] == "B1" or sem == "2026-S1")) for z in reader(sem)]  # noqa: E731
    points, stop = oh.town_series(no_res, codes, sems, published, "2026-S1")
    assert len(points) == 1 and "residenziali" in stop
    snap = {"lastSemester": "2026-S1", "commonSemesters": ["2025-S2", "2026-S1"],
            "towns": {"046018": {"town": "Massarosa", "semesters": ["2025-S2", "2026-S1"], "points": [
                {"semester": "2025-S2", "saleMean": 1300.0, "rentMean": 5.0}, {"semester": "2026-S1", "saleMean": 1312.5, "rentMean": 5.0}]},
                      "046013": {"town": "Forte dei Marmi", "semesters": ["2025-S1", "2025-S2", "2026-S1"], "points": [
                {"semester": s, "saleMean": 9000.0, "rentMean": 20.0} for s in ("2025-S1", "2025-S2", "2026-S1")]}}}
    metrics = {oh.METRIC: {"meta": {"year": "1° semestre 2026"}, "method": {}, "rows": [
        {"town": "Massarosa", "code": "046018", "saleMean": 1312.5, "rentMean": 5.0},
        {"town": "Forte dei Marmi", "code": "046013", "saleMean": 9000.0, "rentMean": 20.0}]}}
    oh.apply(metrics, snap, oh.SNAPSHOT)
    row = metrics[oh.METRIC]["rows"][0]
    assert row["series"] == {"years": ["2025 S2", "2026 S1"], "values": [1300.0, 1312.5]} and row["componentSeries"]["rent"]["values"] == [5.0, 5.0]
    assert "Forte dei Marmi" in metrics[oh.METRIC]["method"]["historyNote"]
    # Ripresa: un Comune non raggiungibile lascia lo snapshot INCOMPLETE; la corsa dopo riprende i Comuni letti.
    saved = (oh.omi.semesters, oh.omi.town_codes, oh.read_town, oh.zone_codes)
    calls = []
    def flaky(session, sem, co):
        calls.append((co, sem))
        if co == "D730" and session == "giù" and sem == "2025-S2":  # si interrompe a metà Comune
            raise oh.omi.OmiError("consultazione OMI non raggiungibile (x): timed out")
        return reader(sem)
    try:
        oh.omi.semesters = lambda session: list(sems)
        oh.omi.town_codes = lambda session: {"Massarosa": "F035", "Forte dei Marmi": "D730"}
        oh.read_town, oh.zone_codes = flaky, lambda session, sem, co: codes(sem)
        site = {"metrics": {oh.METRIC: {"meta": {"year": "1° semestre 2026", "source": "OMI"}, "rows": [
            {"town": "Massarosa", "code": "046018", "zones": [{"code": c, **v} for c, v in published.items()]},
            {"town": "Forte dei Marmi", "code": "046013", "zones": [{"code": c, **v} for c, v in published.items()]}]}}}
        first = oh.build_snapshot("giù", site)
        assert first["qualityGate"]["status"] == "INCOMPLETE" and first["pending"] == ["Forte dei Marmi"] and "046018" in first["towns"]
        assert [p["semester"] for p in first["partial"]["046013"]] == ["2026-S1"], first["partial"]
        calls.clear()
        second = oh.build_snapshot("su", site, first)
        assert second["qualityGate"]["status"] == "PASS" and calls == [("D730", "2025-S2"), ("D730", "2025-S1")], calls
        assert second["commonSemesters"] == ["2025-S1", "2025-S2", "2026-S1"]
    finally:
        oh.omi.semesters, oh.omi.town_codes, oh.read_town, oh.zone_codes = saved


def openbdap_refresh_cases() -> None:
    """Rendiconti ritrasmessi: differenze campo per campo, snapshot e catalogo aggiornati con le formule pubblicate."""
    import copy
    import openbdap_refresh as orf

    snap = json.loads((ROOT / orf.SNAPSHOT).read_text(encoding="utf-8"))
    site = json.loads((ROOT / "data" / "site-data.json").read_text(encoding="utf-8"))
    fresh = {2025: copy.deepcopy({t: v["years"]["2025"] for t, v in snap["raw"].items()})}
    assert orf.differences(snap, fresh) == []
    new = fresh[2025]["Camaiore"]["available_administration_result_code_0502"] - 723087.21  # indipendente dallo snapshot corrente
    fresh[2025]["Camaiore"]["available_administration_result_code_0502"] = new
    fresh[2025]["Camaiore"]["population_at_1_january"] = 1  # la popolazione non viene dall'archivio: ignorata
    diffs = orf.differences(snap, fresh)
    assert [(d["town"], d["field"]) for d in diffs] == [("Camaiore", "available_administration_result_code_0502")], diffs
    changed = orf.apply(snap, site, diffs, {"x": {}})
    assert changed == ["availableAdministrationResultPerResident"]
    metric = site["metrics"]["availableAdministrationResultPerResident"]
    row = next(r for r in metric["rows"] if r["town"] == "Camaiore")
    pop = snap["raw"]["Camaiore"]["years"]["2025"]["population_at_1_january"]
    import update_bilanci_v160 as pub
    assert pub.format_currency(-114.87439997486806) == "-115\u00a0€"
    assert abs(row["value"] - (new / pop)) < 1e-9 and row["series"]["values"][-1] == row["value"] and row["formatted"] == pub.format_currency(new / pop)
    total = sum(snap["raw"][t]["years"]["2025"]["available_administration_result_code_0502"] for t in snap["raw"])
    pops = sum(snap["raw"][t]["years"]["2025"]["population_at_1_january"] for t in snap["raw"])
    assert abs(metric["aggregate"]["value"] - total / pops) < 1e-9 and snap["refreshLog"][-1]["differences"] == diffs


def openbdap_debt_cases() -> None:
    """Debito D1: somma delle voci D.1 dei Comuni con Stato patrimoniale trasmesso; nessuna voce = zero; voce vuota = zero."""
    import openbdap_benchmarks as ob

    def row(prov: str, com: str, l2: str, l3: str, value: str) -> dict[str, str]:
        return {"Codice Tipologia Soggetto": "ELCOMU", "Codice Provincia": prov, "Codice Comune": com,
                "Codice II Livello": l2, "Codice III Livello": l3, "Consistenza Anno Corrente": value}
    rows = [row("046", "018", "04", "01", "1772818.9"), row("046", "018", "04", "01", "5623811.46"), row("046", "018", "04", "01", ""),
            row("046", "018", "04", "02", "999"), row("046", "018", "70", "00", "1"),
            row("046", "030", "70", "00", "1"),  # nessun debito da finanziamento
            row("046", "033", "04", "01", "5")]  # totale del passivo assente: Comune non coperto
    assert ob.debt_index(rows) == {"046018": 1772818.9 + 5623811.46, "046030": 0.0}
    assert ob.DEBT in ob.ALL_METRICS and ob.DEBT not in ob.METRICS
    # Spese rigide: indicatore 1.1 per Comune; non valorizzato = non coperto; numeratore = indicatore × entrate correnti.
    import io as _io
    import zipfile as _zip
    head = ("Codice Tipologia Soggetto;Codice Provincia;Codice Comune;Codice Tipologia Indicatore Sintetico 2)a;Codice Indicatore Sintetico 2)a;"
            "Indicatore Tutte Le Missioni;Indicatore Tutte Le Spese al Netto Missione 13")
    lines = [head, "ELCOMU;046;018;01;01;20.66;0", "ELCOMU;046;018;01;02;99;", "ELCOMU;046;030;1;1;;", "ELPROV;046;000;01;01;5;",
             "ELCOMU;050;026;01;01;;22",  # solo la colonna al netto della Missione 13: si usa
             "ELCOMU;050;027;01;01;;0",  # zero segnaposto: non coperto
             "ELCOMU;018;094;01;01;31.8;", "ELCOMU;018;094;01;01;22.5;",  # Comuni fusi con valori diversi: esclusi
             "ELCOMU;046;033;01;01;25;", "ELCOMU;046;033;01;01;25;"]  # duplicato coerente: tenuto
    buf = _io.BytesIO()
    with _zip.ZipFile(buf, "w") as z:
        z.writestr("2025_Rendiconto PDI Sintetici Allegato 2-a_TOSCANA.csv", "\n".join(lines))
        z.writestr("Rendiconto PDI Sintetici Allegato 2-a.pdf", "%PDF")
    rigid = ob.rigid_index(buf.getvalue(), "TOSCANA")
    assert rigid == {"046018": 20.66, "050026": 22.0, "046033": 25.0}, rigid
    assert rigid.fallback == {"050026"} and rigid.ambiguous == {"018094"}
    tables = {"entrate": {("046018", k): [{"Accertamenti": v}] for k, v in (("01", "100"), ("02", "50"), ("03", "50"))}, "rigide": rigid}
    n, d = ob.components({**tables, "spese": {}, "missioni": {}, "risultato": {}}, "046018", ob.RIGID)
    assert d == 200 and abs(n / d * 100 - 20.66) < 1e-12 and ob.is_ratio(ob.RIGID) and ob.RIGID not in ob.RATIOS


def fiscal_recovery_history_cases() -> None:
    """Recupero fiscale SIOPE: codici «a seguito di attività di verifica e controllo», dicembre, popolazione del file."""
    import fiscal_recovery_history as fh

    head = ('"Codice istat provincia";"Codice istat comune";"Descrizione Tipo Ente BDAP";"Anno/Mese calendario";'
            '"Codice Gestionale Enti Locali";"Descrizione CG";"Popolazione ISTAT";"Importo cumulato"')
    def csv_year(year: int) -> bytes:
        lines = [head]
        for i, c in enumerate(fh.TOWNS):
            for month, amount in ((f"{year}/11", 1.0), (f"{year}/12", 100.0 + i + year - 2024)):
                lines.append(f'"{c[:3]}";"{c[3:]}";"COMUNI";"{month}";"E1010106002";"Imposte municipale propria riscosse a seguito di attività di verifica e controllo";"1000";"{amount}"')
                lines.append(f'"{c[:3]}";"{c[3:]}";"COMUNI";"{month}";"E1010106001";"Imposta municipale propria riscossa a seguito dell\'attività ordinaria";"1000";"999"')
        return "\n".join(lines).encode("cp1252")
    def fetch(url: str) -> bytes:
        year = int(url.rsplit("_", 1)[1].split(".")[0])
        return b'{"error": {"message": "Cannot convert data to csv"}}' if year < 2024 else csv_year(year)
    published = {c: (101.0 + i) / 1000 for i, c in enumerate(fh.TOWNS)}
    fh.PAUSE = 0.0
    calls: list[str] = []
    def flaky(url: str) -> bytes:  # primo tentativo 2025 con errore di conversione, poi il file
        calls.append(url)
        if "2025" in url and calls.count(url) == 1:
            return b'{"error": {"message": "Cannot convert data to csv"}}'
        return fetch(url)
    snap = fh.build_snapshot(flaky, published, 2025)
    assert calls.count(fh.URL.format(year=2023)) == fh.ATTEMPTS
    assert snap["years"] == [2024, 2025] and "2023" in snap["stoppedAt"], snap["stoppedAt"]
    metric = {fh.METRIC: {"meta": {"year": "2025"}, "method": {}, "rows": [{"town": n, "code": c, "value": published[c]} for c, n in fh.TOWNS.items()]}}
    fh.apply(metric, snap, fh.SNAPSHOT)
    assert metric[fh.METRIC]["rows"][0]["series"]["values"] == [0.1, 0.101]
    try:
        fh.build_snapshot(fetch, {**published, "046033": 1.0}, 2025)
    except fh.RecoveryHistoryError:
        pass
    else:
        raise AssertionError("anno pubblicato diverso accettato")


def lotto1_history_cases() -> None:
    """Costo rifiuti ISPRA (solo righe comunali, anni consecutivi) e stagionalità regionale (mesi = presenze)."""
    import waste_cost_history as wh
    import seasonality_history as sh

    towns = ["Camaiore", "Forte dei Marmi", "Massarosa", "Pietrasanta", "Seravezza", "Stazzema", "Viareggio"]
    def page(year: int, p: int) -> str:
        if p > 1:
            return "<table></table>"
        rows = []
        for i, t in enumerate(towns):
            n = 2 if (t == "Stazzema" and year < 2020) else 1  # gestione aggregata prima del 2020: la serie si ferma
            rows.append(f"<tr><td>{t}</td><td>LU</td><td>{n}</td><td>1.000</td>" + "<td>1</td>" * 10 + f"<td>{200 + i + year - 2020},50</td></tr>")
        return "<table>" + "".join(rows) + "</table>"
    def fetch(url: str) -> str:
        year = int(url.split("aa=")[1].split("&")[0]); p = int(url.split("&p=")[1].split("&")[0])
        return page(year, p)
    pub = {t: 200 + i + 4 + 0.5 for i, t in enumerate(towns)}
    snap = wh.build_snapshot(fetch, pub, 2024)
    assert snap["years"] == [2020, 2021, 2022, 2023, 2024] and "Stazzema" in snap["stoppedAt"], snap["stoppedAt"]
    metric = {wh.METRIC: {"meta": {"year": "2024"}, "method": {}, "rows": [{"town": t, "value": v} for t, v in pub.items()]}}
    wh.apply(metric, snap, wh.SNAPSHOT)
    assert metric[wh.METRIC]["rows"][0]["series"]["values"][0] == 200.5
    try:
        wh.build_snapshot(fetch, {**pub, "Viareggio": 1.0}, 2024)
    except wh.WasteHistoryError:
        pass
    else:
        raise AssertionError("anno pubblicato diverso accettato")
    months = [10.0] * 9 + [100.0, 200.0, 300.0]
    assert abs(sh.share(months) - 600 / 690 * 100) < 1e-9


def rgs_staff_history_cases() -> None:
    """Personale RGS: intestazioni con tabulazioni, zero dichiarato senza causali, serie consecutive, confronto con copertura."""
    import json as _json
    import rgs_staff_history as rh

    towns = list(rh.TOWNS)
    bdap = {c: f"9{i}0000000000000000" for i, c in enumerate(towns)} | {"045001": "8100000000000000000", "001001": "8200000000000000000"}
    inst = {c: str(1000 + i) for i, c in enumerate(bdap)}
    t_head = ('"Anno Rilevazione";"Descrizione Tipo Istituzione";"Codice Istituzione";"Codice Ente BDAP";"Descrizione Ente";'
              + ";".join(f'"{f}"' for f in rh.STAFF_FIELDS + rh.HIRE_FIELDS + rh.CESS_FIELDS) + ";")
    a_head = '"Anno Rilevazione";"Descrizione Tipo Istituzione";"Codice Istituzione";"Codice Ente BDAP";"Descrizione Ente";"Descrizione Fascia Eta";"Numero Dipendenti Donne";"Numero Dipendenti Uomini"'
    f_head = '"Anno Rilevazione";"Descrizione Tipo Istituzione";"Codice Istituzi\t\tone";"Codice Ente BDAP";"Descrizione Ente";"Descrizione Causale";"Donne";"Uomini";'
    def files(year: int) -> dict[str, str]:
        t, a, h, c = [t_head], [a_head], [f_head], [f_head]
        for code, ident in bdap.items():
            pre = f'"{year}";"COMUNI";"{inst[code]}";"{ident}";"COMUNE {code}"'
            hires = 0 if code == "046030" else 2  # Stazzema: nessun assunto, nessuna riga per causale
            t.append(pre + f";10;10;0;0;0;0;{hires};0;1;0;")
            old = 4 if (code == "046005" and year == 2022) else 5  # Camaiore 2022: totale per età ≠ personale
            a += [pre + ';"Da 35 a 39 anni";2;2', pre + ';"Da 50 A 54 anni";3;3', pre + f';"Da 55 a 59 anni";{old};5']
            if hires:
                h += [pre + ';"CONCORSO";1;0', pre + ';"PASSAGGI DA ALTRE AMMINISTRAZIONI";0;1']
            c.append(pre + ';"COLLOCAMENTO A RIPOSO";1;0')
        return {"turnover": t, "age": a, "hires": h, "cessations": c}
    def fetch(url: str) -> bytes:
        if "Anagrafe" in url:
            rows = ['"Id_Ente";"Codice_ISTAT_Comune"'] + [f'"{i}";"{c}"' for c, i in bdap.items()]
            return "\n".join(rows).encode()
        if "formazione" in url:
            year = int(url.split("anno=")[1].split("&")[0])
            if year < 2023:
                return _json.dumps({"anno": str(year), "ripartizione": []}).encode()
            fl = {"media_donne": "2", "totale": "10", "uomini": "4", "media_totale": "1.5", "media_uomini": "1", "donne": "6"}
            return _json.dumps({"anno": str(year), "ripartizione": [{"TOTALE": [fl]}, {"FUNZIONI LOCALI": [fl]}]}).encode()
        year = int(url.rsplit("/", 1)[1][:4])
        if year < 2022:
            raise rh.Unavailable(url)
        key = next(k for k, n in rh.FILES.items() if n in url)
        return "\n".join(files(year)[key]).encode()
    population = {c: 1000 for c in bdap} | {"045002": 10}
    orig, orig_min = rh.frozen_population, rh.ANAGRAFE_MIN
    rh.frozen_population, rh.ANAGRAFE_MIN = (lambda root=None: (population, {bdap["045001"]: "045001"}, "P2")), 1
    try:
        def row(code: str) -> dict:
            return {"town": rh.TOWNS[code], "code": code}
        metrics = {
            rh.AGE: {"meta": {"year": "2024"}, "method": {}, "rows": [row(c) | {"staffAt31Dec": 20.0, "parts": [
                {"selectorLabel": "55+", "count": 10, "value": 50.0, "label": "55 anni e oltre"}, {"selectorLabel": "40–54", "count": 6, "value": 30.0},
                {"selectorLabel": "<40", "count": 4, "value": 20.0}]} for c in towns]},
            rh.TURNOVER: {"meta": {"year": "2024"}, "method": {}, "rows": [row(c) | {"netHires": 0.0 if c == "046030" else 1.0, "netCessations": 1.0,
                          "value": -5.0 if c == "046030" else 0.0} for c in towns]},
            rh.TRAINING: {"meta": {"year": "2024"}, "method": {}, "aggregate": {"parts": [{"value": v} for v in (1.5, 10, 1, 2)]},
                          "rows": [row(c) | {"parts": [{"selectorLabel": k, "value": v, "label": k} for k, v in zip(rh.TRAINING_PARTS, (1.5, 10, 1, 2))]} for c in towns]},
            rh.PER1000: {"meta": {"year": "2024"}, "method": {}, "rows": [row(c) | {"staffAt31Dec": 20.0, "residentPopulation": 1000, "value": 20.0} for c in towns]},
            "population": {"rows": [{"town": rh.TOWNS[c], "series": {"years": [2022, 2023, 2024], "values": [1000, 1000, 1000]}} for c in towns]},
        }
        hist, bench = rh.build_snapshots(fetch, metrics)
        wrong = _json.loads(_json.dumps(metrics))
        wrong[rh.AGE]["rows"][0]["parts"][0]["count"] = 11
        try:
            rh.build_snapshots(fetch, wrong)
        except rh.StaffHistoryError as error:
            assert "fasce" in str(error), error
        else:
            raise AssertionError("fasce diverse dalle pubblicate accettate")
    finally:
        rh.frozen_population, rh.ANAGRAFE_MIN = orig, orig_min
    assert hist["staff"]["years"] == [2022, 2023, 2024], hist["staff"]
    e = lambda b55, b50, b35, hires=0, cess=0: {"bands": {"55": b55, "50": b50, "35": b35, "20": 1}, "grossHires": hires, "grossCessations": cess}
    assert rh.cohort_consistent(e(10, 5, 5), e(12, 4, 5, cess=1))
    assert not rh.cohort_consistent(e(10, 5, 5), e(5, 10, 5, cess=2)), "55+ cala più dei cessati"
    assert not rh.cohort_consistent(e(10, 2, 5), e(20, 2, 5, hires=1)), "55+ cresce più della fascia 50–54 e degli assunti"
    assert hist["age"]["years"] == [2023, 2024] and "Camaiore" in hist["age"]["stoppedAt"], hist["age"]
    assert hist["turnover"]["years"] == [2022, 2023, 2024] and hist["training"]["years"] == [2023, 2024], (hist["turnover"]["years"], hist["training"])
    t = bench["benchmarks"]["tuscany"]
    assert t["age"]["municipalities"] == 8 and abs(t["age"]["coverageShare"] - 8000 / 8010) < 1e-12 and t["age"]["shares"] == [50.0, 30.0, 20.0], t["age"]
    rh.apply(metrics, hist, rh.SNAPSHOT)
    assert metrics[rh.AGE]["rows"][1]["componentSeries"]["<40"]["values"] == [20.0, 20.0]
    assert metrics[rh.PER1000]["rows"][0]["series"]["values"] == [20.0, 20.0, 20.0]
    rh.apply_benchmark(rh.TURNOVER, metrics[rh.TURNOVER], bench, "x")
    assert metrics[rh.TURNOVER]["meta"]["benchmark"]["italy"] is not None


def ftth_history_cases() -> None:
    """FTTH: date a una o due cifre, edizione pubblicata = catalogo, serie ferma al primo CSV non leggibile."""
    from datetime import date as _date
    import ftth_history as fh

    js = ("var c=''; c+='<h2>Consistenze rilevate al 05/10/2026 (rev.)</h2> Dati Comunali <a href=\"u/2026q3.csv\"><u>CSV</u></a>';"
          "c+='<h2>Consistenze rilevate al 30/6/2026</h2> Dati Comunali <a href=\"u/2026q2.csv\"><u>CSV</u></a>';"
          "c+='<h2>Consistenze rilevate al 31/3/2026</h2> Dati Comunali <a href=\"u/2026q1.csv\"><u>CSV</u></a>';"
          "c+='<h2>Consistenze rilevate al 31/12/2025</h2> Dati Comunali <a href=\"u/2025q4.csv\"><u>CSV</u></a>';")
    assert [d for _, d in fh.editions(js)] == [_date(2026, 10, 5), _date(2026, 6, 30), _date(2026, 3, 31), _date(2025, 12, 31)]
    def rec(code: str, q: int) -> dict:
        return {"copertura_ftth_desi_pct": 50.0 + q, "copertura_ftth_20m_pct": 40.0 + q, "famiglie_residenti": 1000 if q > 1 else 1200,
                "famiglie_ftth": None if code == "046013" else 500 + q}
    def parse(body: bytes) -> dict:
        q = int(body.decode())
        if q == 0:
            raise ValueError("colonna 20 m assente")
        return {c: rec(c, q) for c in fh.TOWNS}
    def fetch(url: str) -> bytes:
        return js.encode() if url.endswith("report.js") else {"u/2026q3.csv": b"3", "u/2026q2.csv": b"2", "u/2026q1.csv": b"1", "u/2025q4.csv": b"0"}[url]
    metrics = {k: {"meta": {}, "method": {}, "rows": [{"town": t, "code": c, "value": v} for c, t in fh.TOWNS.items()
               for v in [fh.values(rec(c, 3))[k]]]} for k in (*fh.PCT, *fh.COUNTS)}
    snap = fh.build_snapshot(fetch, parse, metrics, _date(2026, 10, 5))
    assert snap["dates"]["ftthCoverageDesi"] == ["2026-06-30", "2026-10-05"] and "2026-03-31" in snap["stoppedAt"] and "famiglie" in snap["stoppedAt"], snap
    fh.apply(metrics, snap, fh.SNAPSHOT)
    rows = {r["town"]: r for r in metrics["ftthCoverageDesi"]["rows"]}
    assert rows["Massarosa"]["series"]["values"] == [52.0, 53.0] and "series" not in metrics["ftthReachedHouseholds"]["rows"][0]
    assert snap["towns"]["Massarosa"]["2026-06-30"]["ftthReachedHouseholds"] == 502.0
    metrics["ftthCoverage20m"]["rows"][0]["value"] = 1.0
    try:
        fh.build_snapshot(fetch, parse, metrics, _date(2026, 10, 5))
    except fh.FtthHistoryError:
        pass
    else:
        raise AssertionError("edizione diversa dal pubblicato accettata")


def fuel_benchmark_cases() -> None:
    """Carburanti: mediana degli impianti del territorio, primo prezzo per impianto, estrazioni coerenti, Comuni = pubblicati."""
    import fuel_benchmark as fb

    anag = ["Estrazione del 2026-11-27", "idImpianto|Gestore|Bandiera|Tipo Impianto|Nome Impianto|Indirizzo|Comune|Provincia|Latitudine|Longitudine"]
    prices = ["Estrazione del 2026-11-27", "idImpianto|descCarburante|prezzo|isSelf|dtComu"]
    n = 0
    for prov, town, count, base in (("LU", "MASSAROSA", 3, 1.90), ("FI", "FIRENZE", 1500, 1.95), ("RM", "ROMA", 15000, 2.00)):
        for k in range(count):
            n += 1
            anag.append(f"{n}|G|B|Stradale|N|I|{town}|{prov}|0|0")
            prices += [f"{n}|Benzina|{base + (k % 3) * 0.001:.3f}|1|x", f"{n}|Benzina|9.999|1|x", f"{n}|Gasolio|{base + 0.2:.3f}|1|x", f"{n}|Benzina|1.5|0|x"]
    pub = {"Massarosa": {"benzina": 1.901, "gasolio": 2.1}}
    snap = fb.build_snapshot("\n".join(anag).encode(), "\n".join(prices).encode(), pub, "2026-11-27")
    t, i = snap["benchmarks"]["tuscany"], snap["benchmarks"]["italy"]
    assert t["benzina"]["stations"] == 1503 and abs(t["benzina"]["median"] - 1.951) < 1e-9, t
    assert i["benzina"]["stations"] == 16503, i
    metric = {"meta": {"year": "2026-11-27"}, "rows": [{"parts": [{"label": "Benzina self"}, {"label": "Gasolio self"}]}]}
    fb.apply(metric, snap, "x")
    assert metric["meta"]["benchmark"]["part"] == "Benzina self" and metric["meta"]["benchmark"]["italy"] == i["benzina"]["median"]
    for bad_pub, bad_year in (({"Massarosa": {"benzina": 1.95, "gasolio": 2.1}}, "2026-11-27"), (pub, "2026-11-12")):
        try:
            fb.build_snapshot("\n".join(anag).encode(), "\n".join(prices).encode(), bad_pub, bad_year)
        except fb.FuelBenchmarkError:
            pass
        else:
            raise AssertionError("confronto carburanti incoerente accettato")


def pun_ev_points_cases() -> None:
    """PUN: pagine ArcGIS, totali coerenti Comuni = Regioni = storico, Toscana 273/273, Comuni della Versilia univoci."""
    import json as _json
    from urllib.parse import parse_qs, urlsplit
    import pun_ev_points as pun

    regions = ["Toscana"] + [f"R{k}" for k in range(19)]
    comuni = [{"FID": i + 1, "COMUNE": t, "DEN_PROV": "Lucca", "DEN_REG": "Toscana", "Conteggio": 2} for i, t in enumerate(pun.TOWNS.values())]
    comuni += [{"FID": 100 + k, "COMUNE": f"T{k}", "DEN_PROV": "X", "DEN_REG": "Toscana", "Conteggio": 1} for k in range(266)]
    comuni += [{"FID": 1000 + k, "COMUNE": f"C{k}", "DEN_PROV": "Y", "DEN_REG": regions[1 + k % 19], "Conteggio": 1} for k in range(7600)]
    tus = sum(c["Conteggio"] for c in comuni if c["DEN_REG"] == "Toscana")
    regioni = [{"FID": i, "DEN_REG": r, "Conteggio": tus if r == "Toscana" else sum(c["Conteggio"] for c in comuni if c["DEN_REG"] == r)} for i, r in enumerate(regions)]
    storico = [{"FID": 1, "Storico": 1719792000000, "Punti_di_ricarica": 1}, {"FID": 2, "Storico": 1759276800000, "Punti_di_ricarica": len(comuni) + 7}]
    layers = {"Comuni_Italiani": comuni, "Regioni_Italiane": regioni, "Installazioni_storico": storico}
    def fetch(url: str) -> bytes:
        layer = url.split("/services/")[1].split("/")[0]
        q = parse_qs(urlsplit(url).query)
        start, count = int(q["resultOffset"][0]), int(q["resultRecordCount"][0])
        rows = layers[layer][start:start + count]
        return _json.dumps({"features": [{"attributes": r} for r in rows], "exceededTransferLimit": start + count < len(layers[layer])}).encode()
    pop = {c: 1000 for c in pun.TOWNS}
    snap = pun.build_snapshot(fetch, pop, 3_000_000, 60_000_000)
    assert snap["referenceDate"] == "2025-10-01" and snap["towns"]["046018"]["per1000"] == 2.0, snap["towns"]["046018"]
    assert snap["benchmarks"]["tuscany"]["points"] == 280 and snap["benchmarks"]["italy"]["points"] == len(comuni) + 7
    metric = {"meta": {"year": "2026"}, "method": {}, "aggregate": {}, "rows": [{"town": t, "code": c} for c, t in pun.TOWNS.items()]}
    pun.apply(metric, snap, "x")
    assert metric["meta"]["year"] == "1 ottobre 2025" and metric["rows"][0]["count"] == 2 and metric["aggregate"]["value"] == 2.0
    storico[-1]["Punti_di_ricarica"] += 1
    try:
        pun.build_snapshot(fetch, pop, 3_000_000, 60_000_000)
    except pun.PunError:
        pass
    else:
        raise AssertionError("totali PUN incoerenti accettati")


def tpl_gtfs_cases() -> None:
    """TPL GTFS: calendario della giornata, join spaziale ai confini Istat, corse/punti/ampiezza per Comune, confronto Toscana
    sui 273 Comuni, controllo del metodo sul file ferroviario invariato e materializzazione dei tre indicatori."""
    import io as _io
    import struct as _struct
    import zipfile as _zip
    from datetime import date as _date
    import gtfs_tpl as gt
    import materialize_mobilita_tpl_v119 as tpl

    codes = list(gt.TOWNS) + [f"0{k:05d}" for k in range(266)]
    centers = [(43.0 + 0.01 * k, 10.5) for k in range(273)]
    squares = []
    for lat, lon in centers:
        x, y = gt.utm32(lat, lon)
        squares.append([(x - 300, y - 300), (x - 300, y + 300), (x + 300, y + 300), (x + 300, y - 300), (x - 300, y - 300)])
    shp = bytearray(100)
    for i, ring in enumerate(squares + [squares[0]]):  # l'ultimo poligono è fuori regione (COD_REG 8)
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        body = _struct.pack("<i4d2i", 5, min(xs), min(ys), max(xs), max(ys), 1, len(ring)) + _struct.pack("<i", 0)
        body += b"".join(_struct.pack("<2d", *p) for p in ring)
        shp += _struct.pack(">2i", i + 1, len(body) // 2) + body
    fields = [("COD_REG", "N", 2), ("PRO_COM_T", "C", 6)]
    recs = [(9, c) for c in codes] + [(8, "999999")]
    rlen = 1 + sum(f[2] for f in fields)
    dbf = bytearray(_struct.pack("<4xIHH20x", len(recs), 32 + 32 * len(fields) + 1, rlen))
    for name, typ, size in fields:
        dbf += name.encode().ljust(11, b"\0") + typ.encode() + b"\0" * 4 + bytes([size]) + b"\0" * 15
    dbf += b"\x0d"
    for reg, code in recs:
        dbf += b" " + str(reg).rjust(2).encode() + code.encode()
    zb = _io.BytesIO()
    with _zip.ZipFile(zb, "w") as z:
        z.writestr("Limiti01012026_g/Com01012026_g/Com01012026_g_WGS84.shp", bytes(shp))
        z.writestr("Limiti01012026_g/Com01012026_g/Com01012026_g_WGS84.dbf", bytes(dbf))
    boundaries = zb.getvalue()

    def feed(stops, trips, times, cal):
        b = _io.BytesIO()
        with _zip.ZipFile(b, "w") as z:
            z.writestr("stops.txt", "stop_id,stop_lat,stop_lon,location_type\n" + "\n".join(stops))
            z.writestr("trips.txt", "route_id,service_id,trip_id\n" + "\n".join(trips))
            z.writestr("stop_times.txt", "trip_id,arrival_time,departure_time,stop_id,pickup_type,drop_off_type\n" + "\n".join(times))
            z.writestr("calendar.txt", "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n" + "\n".join(cal))
        return b.getvalue()

    stops = [f"S{k},{lat},{lon}," for k, (lat, lon) in enumerate(centers)] + ["X,45.9,8.0,"]
    bus_trips, bus_times = [], []
    for k in range(260):  # 260 Comuni con servizio bus; i Comuni 260-272 senza servizio
        for n in range(2):
            bus_trips.append(f"R{k},WED,B{k}_{n}")
            bus_times.append(f"B{k}_{n},{6 + n:02d}:00:00,{6 + n:02d}:00:00,S{k},0,0")
            bus_times.append(f"B{k}_{n},{24 + n:02d}:30:00,{24 + n:02d}:30:00,S{k},1,0")  # solo discesa: non conta per l'ampiezza
    bus_trips.append("R0,SUN,BS")
    bus_times.append("BS,05:00:00,05:00:00,S0,0,0")  # servizio festivo: fuori giornata
    bus = feed(stops, bus_trips, bus_times, ["WED,0,0,1,0,0,0,0,20261125,20261215", "SUN,0,0,0,0,0,0,1,20261125,20261215"])
    rail = feed(stops, ["T,ALL,R1", "T,ALL,R2"], ["R1,05:10:00,05:10:00,S2,0,0", "R1,05:20:00,05:20:00,S6,0,0", "R2,22:00:00,22:00:00,S2,0,0"],
                ["ALL,1,1,1,1,1,1,1,20260101,20261212"])
    files = {gt.BOUNDARIES_URL: boundaries, gt.BUS_URL: bus, gt.RAIL_URL: rail}
    pop = {c: 2000 for c in gt.TOWNS}
    import hashlib as _h
    previous = {"referenceDate": "2026-08-26", "rules": {"trip": "r"}, "derivation": {"metricKeys": list(tpl.TPL_KEYS)},
                "sources": {"GTFS Trenitalia": {"sha256": _h.sha256(rail).hexdigest()}},
                "raw": {name: {"railTrips": {"046018": 2, "046033": 1}.get(code, 0)} for code, name in gt.TOWNS.items()}}
    snap = gt.build_snapshot(files.__getitem__, _date(2026, 12, 2), "mercoledì feriale di dicembre", pop, 3_000_000, previous)
    mas, via = snap["raw"]["Massarosa"], snap["raw"]["Viareggio"]
    assert (mas["trips"], mas["busTrips"], mas["railTrips"], mas["activeAccessPoints"], mas["routes"]) == (4, 2, 2, 2, 2), mas
    assert (mas["first"], mas["last"], mas["serviceSpanHours"], mas["lastDisplay"]) == ("05:10:00", "22:00:00", 16.83, "22:00"), mas
    assert via["first"] == "05:20:00" and via["serviceSpanHours"] == 1.67 and mas["tripsPer1000"] == 2.0, via
    assert snap["raw"]["Camaiore"]["serviceSpanHours"] == 1.0 and "riprodotte 7/7" in snap["methodCheck"]
    t = snap["tuscany"]
    assert (t["served"], t["trips"], t["accessPoints"]) == (260, 523, 262) and t["tripsMean"] == 523 / 273, t
    assert abs(t["serviceSpanMean"] - (258 + 16.83 + 1.67) / 260) < 1e-12, t
    previous["raw"]["Massarosa"]["railTrips"] = 3
    try:
        gt.build_snapshot(files.__getitem__, _date(2026, 12, 2), "x", pop, 3_000_000, previous)
    except gt.GtfsError as error:
        assert "metodo non riprodotto" in str(error), error
    else:
        raise AssertionError("metodo ferroviario non riprodotto accettato")
    try:
        gt.build_snapshot(files.__getitem__, _date(2026, 12, 20), "x", pop, 3_000_000, None)
    except gt.GtfsError as error:
        assert "fuori dalla finestra" in str(error), error
    else:
        raise AssertionError("giornata fuori dal calendario accettata")

    site = json.loads((ROOT / "data/site-data.json").read_text(encoding="utf-8"))
    tpl.apply_snapshot(site, snap)
    trips = site["metrics"]["scheduledTplTripsPer1000"]
    assert trips["meta"]["year"] == "2 dicembre 2026" and trips["method"]["snapshot"] == "data/source-snapshots/mobilita-tpl-2026-12-02.json"
    assert trips["meta"]["benchmark"]["tuscany"] == 523 / 273 and trips["meta"]["benchmark"]["normalized"]["tuscany"] == 523 / 3_000_000 * 1000
    assert site["details"]["046018"]["mobility"]["tpl"]["trips"] == 4 and "dicembre" in trips["method"]["caveat"]
    snap["tuscany"]["tripsMean"] += 1
    try:
        tpl.validate_snapshot(snap, site["towns"])
    except RuntimeError:
        pass
    else:
        raise AssertionError("confronto Toscana incoerente accettato")


def irpef_history_cases() -> None:
    """Addizionale IRPEF: elenchi MEF annuali, varianti di scrittura uniformate, anni consecutivi, ultimo anno = pubblicato."""
    import irpef_history as ih

    head = "CODICE_CATASTALE;COMUNE;PR;ALIQUOTA;FASCIA;ALIQUOTA_2;FASCIA_2;ALIQUOTA_3;FASCIA_3;FLAG_NUOVA;IMPORTO_ESENTE"
    def listing(year: int) -> bytes:
        lines = [head, "A001;ABANO TERME;PD;0,8;Aliquota unica;;;;;0;"]
        for code, cat in ih.TOWNS.items():
            name = ih.NAMES[code]
            if year >= 2020:
                lines.append(f"{cat};{name};LU;0;Esenzione per redditi imponibili fino a euro 10.000,00;0,8;Aliquota unica;;;0;10000")
            elif year >= 2018:  # vecchia scrittura: stessa regola
                lines.append(f"{cat};{name};LU;0,5;Applicabile a applicabile a scaglione sino ad euro 25.000,00;0,8;Applicabile a redditi superiori a 25,000,00 \x80;;;0;0")
            elif code == "046024":  # disciplina ambigua: interrompe la serie
                lines.append(f"{cat};{name};LU;0,5;Applicabile a redditi da lavoro dipendente;;;;;0;0")
            else:
                lines.append(f"{cat};{name};LU;0,6;Aliquota ordinaria;;;;;0;0")
        return "\n".join(lines).encode("cp1252", "replace")

    def fetch(url: str) -> bytes:
        year = int(url.rsplit("=", 1)[1])
        return listing(year)

    published = {c: [160.0, 240.0, 400.0] for c in ih.TOWNS}
    snap = ih.build_snapshot(fetch, published, 2025)
    assert snap["years"] == list(range(2018, 2026)), snap["years"]
    assert "2017 PIETRASANTA" in snap["stoppedAt"], snap["stoppedAt"]
    assert snap["series"]["046018"]["20000"][:2] == [100.0, 100.0], "scaglioni 0,5% fino a 25.000 €"
    assert snap["series"]["046018"]["50000"][0] == 325.0
    assert snap["towns"]["046018"]["2018"]["wording"] and not snap["towns"]["046018"]["2025"]["wording"]
    metric = {ih.METRIC: {"rows": [{"town": ih.NAMES[c], "code": c, "parts": [{"selectorLabel": ih.label(n), "value": v} for n, v in zip(ih.ib.SCENARIOS, published[c])]} for c in ih.TOWNS],
                          "meta": {}, "method": {"caveat": "X."}}}
    ih.apply(metric, snap, ih.SNAPSHOT)
    row = metric[ih.METRIC]["rows"][0]
    assert row["series"] == row["componentSeries"]["20.000 €"] and row["componentSeries"]["50.000 €"]["values"][-1] == 400.0
    bad = dict(published); bad["046030"] = [160.0, 240.0, 401.0]
    try:
        ih.build_snapshot(fetch, bad, 2025)
    except ih.IrpefHistoryError:
        pass
    else:
        raise AssertionError("ultimo anno diverso dal pubblicato accettato")
    try:
        ih.build_snapshot(fetch, published, 2017)
    except ih.IrpefHistoryError:
        pass
    else:
        raise AssertionError("anno corrente non leggibile accettato")


def mef_taxpayers_history_cases() -> None:
    """Contribuenti ogni 100 maggiorenni: MEF anno A su POSAS 18+ al 1° gennaio A+2, anni continui, ultimo anno vincolato al pubblicato."""
    import io as _io
    import taxpayers_history as tx

    def zipped(name: str, text: str) -> bytes:
        b = _io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr(name, text)
        return b.getvalue()

    def mef(year: int) -> bytes:
        lines = ["Anno di imposta;Codice catastale;Codice Istat Comune;Denominazione Comune;Sigla Provincia;Numero contribuenti"]
        lines.append(f"{year};A000;046001;Altopascio;LU;9999")
        for i, (code, name) in enumerate(tx.TOWNS.items()):
            lines.append(f"{year};X{i};{code};{name};LU;{1000 * (i + 1) + year}")
        return zipped(f"Redditi_{year}.csv", "\n".join(lines))

    def posas(year: int) -> bytes:
        lines = [f"Popolazione residente al 1° gennaio {year}", "Codice comune;Comune;Età;Totale maschi;Totale femmine;Totale"]
        for i, (code, name) in enumerate(tx.TOWNS.items()):
            ages = {0: 100, 17: 50, 18: 60 + i, 50: 900 + year - 2000, 100: 5}
            for age, n in ages.items():
                lines.append(f"{code};{name};{age};{n // 2};{n - n // 2};{n}")
            lines.append(f"{code};{name};999;0;0;{sum(ages.values())}")
        return zipped(f"POSAS_{year}.csv", "\n".join(lines))

    def fetch(url: str) -> bytes:
        year = int(next(m for m in __import__("re").findall(r"(20\d\d)", url)))
        if "posas" in url:
            if year < 2020:
                raise tx.Unavailable(url)
            return posas(year)
        return mef(year)

    adults = lambda i, y: 60 + i + 900 + y - 2000 + 5
    current = {c: {"taxpayers": 1000 * (i + 1) + 2024, "adultPopulation2026": adults(i, 2026),
                   "value": (1000 * (i + 1) + 2024) / adults(i, 2026) * 100} for i, c in enumerate(tx.TOWNS)}
    snap = tx.build_snapshot(fetch, current, 2024)
    assert snap["years"] == list(range(2018, 2025)), "anni con POSAS a due anni disponibile"
    assert snap["towns"]["046018"]["2018"] == {"taxpayers": 3000 + 2018, "adults": adults(2, 2020)}
    assert snap["archives"]["2018"]["posas"]["date"] == "2020-01-01"
    metric = {tx.METRIC: {"rows": [{"town": n, "code": c, **current[c]} for c, n in tx.TOWNS.items()], "meta": {}, "method": {"caveat": "X."}}}
    tx.apply(metric, snap, tx.SNAPSHOT)
    assert metric[tx.METRIC]["rows"][2]["series"]["values"][0] == (3000 + 2018) / adults(2, 2020) * 100
    bad = {c: dict(v) for c, v in current.items()}; bad["046030"]["adultPopulation2026"] += 1
    for wrong in (bad, ):
        try:
            tx.build_snapshot(fetch, wrong, 2024)
        except tx.TaxpayersError:
            pass
        else:
            raise AssertionError("maggiorenni diversi dal pubblicato accettati")
    try:
        tx.build_snapshot(lambda u: (_ for _ in ()).throw(tx.Unavailable(u)), current, 2024)
    except tx.TaxpayersError:
        pass
    else:
        raise AssertionError("anno corrente assente accettato")


def istat_famiglie_cases(tmp: Path) -> None:
    """Componenti per famiglia: serie comunale, aggregati come componenti/famiglie, Toscana riscontrata sulla riga pubblicata."""
    import io as _io
    from openpyxl import Workbook
    import household_size_history as hh

    years = [2018, 2019, 2020, 2021, 2022, 2023]
    towns = {c: n for c, n in zip(hh.TOWNS, ("Camaiore", "Forte dei Marmi", "Massarosa", "Pietrasanta", "Seravezza", "Stazzema", "Viareggio"))}
    provinces = [("09", f"Prov{i}") for i in range(10)] + [(f"{r:02d}", f"P{r}-{i}") for r in range(1, 21) if r != 9 for i in range(5)]
    fam = {p: [1000.0 + 10 * j + k for j in range(6)] for k, p in enumerate(provinces)}
    size = {p: [2.0 + 0.01 * (k % 7) - 0.005 * j for j in range(6)] for k, p in enumerate(provinces)}

    def book(tus_shift: float = 0.0) -> bytes:
        wb = Workbook(); wb.remove(wb.active)
        for title, kind in (("Tav. 1.1 Comuni", "f"), ("Tav. 4.1 Comuni", "s")):
            ws = wb.create_sheet(title); ws.append([title]); ws.append(["INDICE"]); ws.append([])
            ws.append(["Ripartizione", "Codice regione", "Denominazione regione", "Provincia", "Capoluogo", "Denominazione comune", "Codice comune Istat", *years])
            ws.append(["Nord-ovest", "01", "Piemonte", "Torino", "0", "Agliè", "001001", *([3.0] * 6)])
            for i, (c, n) in enumerate(towns.items()):
                vals = [5000.0 + 100 * i + j for j in range(6)] if kind == "f" else [2.4 - 0.01 * i - 0.02 * j for j in range(6)]
                ws.append(["Centro", "09", "Toscana", "Lucca", "0", n, c, *vals])
        for title, data in (("Tav. 1.2 Province e regioni", fam), ("Tav. 4.2 Province e regioni", size)):
            ws = wb.create_sheet(title); ws.append([title]); ws.append(["INDICE"]); ws.append([])
            ws.append(["Ripartizione", "Codice regione", "Denominazione regione", "Provincia", *years])
            for p in provinces:
                ws.append(["X", p[0], "R", p[1], *data[p]])
            tus = [p for p in provinces if p[0] == "09"]
            tot = [sum(fam[p][j] for p in tus) for j in range(6)]
            row = tot if data is fam else [sum(fam[p][j] * size[p][j] for p in tus) / tot[j] + tus_shift for j in range(6)]
            ws.append(["Centro", "09", "Toscana", "TOTALE", *row])
        b = _io.BytesIO(); wb.save(b); return b.getvalue()

    snap = hh.build_snapshot(book())
    assert snap["years"] == years and snap["provinceCount"] == len(provinces)
    assert snap["towns"]["046018"]["size"][-1] == 2.4 - 0.02 - 0.1
    v = snap["scopes"]["versilia"][-1]
    exp = sum((5000.0 + 100 * i + 5) * (2.4 - 0.01 * i - 0.1) for i in range(7)) / sum(5000.0 + 100 * i + 5 for i in range(7))
    assert abs(v["value"] - exp) < 1e-12
    it = snap["scopes"]["italy"][0]
    assert abs(it["value"] - sum(fam[p][0] * size[p][0] for p in provinces) / sum(fam[p][0] for p in provinces)) < 1e-12
    metric = {"rows": [{"town": n, "code": c, "value": 0} for c, n in towns.items()], "meta": {"year": "2023"}, "method": {}}
    hh.apply(metric, snap, "data/source-snapshots/istat-famiglie-serie-2023.json")
    assert metric["rows"][2]["series"]["years"] == years and metric["rows"][2]["formatted"] == "2,28" and metric["meta"]["benchmark"]["italy"] is not None
    try:
        hh.build_snapshot(book(tus_shift=0.01))
    except hh.HouseholdError:
        pass
    else:
        raise AssertionError("riga toscana pubblicata diversa dall'aggregato accettata")
    upd_file = tmp / "3-Famiglie.xlsx"; upd_file.write_bytes(book())
    real_root = upd.ROOT
    try:
        upd.ROOT = tmp; (tmp / "data/source-snapshots").mkdir(parents=True, exist_ok=True)
        changes = upd.update_istat_famiglie(upd_file, dry_run=False)
        assert (tmp / f"{hh.SNAPSHOT_PREFIX}2023.json").exists() and any("Massarosa" in l for l in changes.lines)
    finally:
        upd.ROOT = real_root


def openbdap_benchmarks_cases() -> None:
    """Confronto bilanci: aggregato sui Comuni che hanno trasmesso, soglia 90% dei residenti, riconciliazione 7/7 obbligatoria."""
    import io as _io
    import urllib.error
    import openbdap_benchmarks as ob

    towns = {"046005": "Camaiore", "046013": "Forte dei Marmi", "046018": "Massarosa", "046024": "Pietrasanta",
             "046028": "Seravezza", "046030": "Stazzema", "046033": "Viareggio"}
    tus = [f"0{p}{i:03d}" for p in (45, 47, 48, 49, 50) for i in range(1, 50)] + list(towns)          # 252 Comuni toscani
    other = [f"0{p:02d}{i:03d}" for p in range(1, 25) for i in range(1, 310)]
    pop = {c: 1000 + int(c[-3:]) for c in tus + other}
    p2 = ["Bilancio demografico", "Codice comune;Comune;Popolazione al 1° gennaio - Totale;Popolazione al 31 dicembre - Totale"]
    p2 += [f"{c};X;{pop[c]};{pop[c]}" for c in pop]
    zp = _io.BytesIO()
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("P2_2025_it_Comuni.csv", "\n".join(p2))

    def region_zip(codes: list[str], reg: str, skip: str | None = None, zone: str = "TOSCANA") -> bytes:
        hdr = "Codice Tipologia Soggetto;Codice Regione;Codice Provincia;Codice Comune"
        e, sp, m, r = ([hdr + ";Codice Titolo;Accertamenti;Riscossioni in C/Competenza"], [hdr + ";Codice Titolo;Impegni;Pagamenti in C/Competenza"],
                       [hdr + ";Codice Missione;Impegni"], [hdr + ";Cod Voce Ris Amm Rend;Totale di Gestione"])
        for c in codes:
            k = int(c[-3:]); pre = f"ELCOMU;{reg};{c[:3]};{c[3:]}"
            for t in ("01", "02", "03"):
                e.append(f"{pre};{t};{100 * k + int(t)};{80 * k}")
            for t in ("01", "02"):
                sp.append(f"{pre};{t};{90 * k + int(t)};{70 * k}")
            for mi in ("01", "04", "05", "06", "07", "08", "09", "10", "11", "12", "14"):
                if not (c == skip and mi == "04"):
                    m.append(f"{pre};{mi};{k * int(mi)}")
            for v in ("0491", "0495", "0502"):
                r.append(f"{pre};{v};{k * 3}")
        b = _io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for name, lines in ((ob.MEMBERS["entrate"], e), (ob.MEMBERS["spese"], sp), (ob.MEMBERS["missioni"], m), (ob.MEMBERS["risultato"], r)):
                z.writestr(f"Bilanci di {name}_{zone}.csv", "\n".join(lines))
            z.writestr("Rendiconto SDB Entrate Riepilogo Titoli.pdf", "doc")
        return b.getvalue()

    def fetcher_for(regions: dict[str, bytes]):
        def fetch(url: str) -> bytes:
            if "P2_2025" in url:
                return zp.getvalue()
            for name, raw in regions.items():
                if url == ob.archive_url(2025, name):
                    return raw
            raise urllib.error.HTTPError(url, 404, "nf", {}, None)
        return fetch

    # Toscana senza un Comune (non trasmesso) e Piemonte+Lombardia con tutto il resto d'Italia: copertura alta.
    regions = {"TOSCANA": region_zip([c for c in tus if c != "045001"], "09", skip="047002"), "PIEMONTE": region_zip(other, "01", zone="PIEMONTE")}
    tables = None
    published = {}
    for metric in ob.METRICS:
        published[metric] = {}
        for c in towns:
            k = int(c[-3:])
            n, d = {"currentRevenueAccruedPerResident": (300 * k + 6, None), "currentExpenditureCommittedPerResident": (90 * k + 1, None),
                    "capitalExpenditureCommittedPerResident": (90 * k + 2, None), "ownRevenueShare": (200 * k + 4, 300 * k + 6),
                    "currentCollectionCapacity": (240 * k, 300 * k + 6), "currentPaymentCapacity": (70 * k, 90 * k + 1)}.get(metric, (None, None))
            if metric in ob.RESULTS:
                n = 3 * k
            if metric in ob.MISSIONS:
                n = sum(k * int(mi) for mi in ob.MISSIONS[metric])
            published[metric][c] = n / d * 100 if d else n / pop[c]
    snap = ob.build_snapshot(2025, fetcher_for(regions), published, towns)
    b = snap["benchmarks"]
    t = b["currentRevenueAccruedPerResident"]["tuscany"]
    assert t["municipalities"] == len(tus) - 1 and t["value"] is not None and 0.9 <= t["populationShare"] < 1
    codes = [c for c in tus if c != "045001"]
    assert abs(t["value"] - sum(300 * int(c[-3:]) + 6 for c in codes) / sum(pop[c] for c in codes)) < 1e-9
    edu = b["educationMissionExpenditurePerResident"]["tuscany"]
    assert edu["municipalities"] == len(tus) - 1, "missione assente dal riepilogo: zero, Comune incluso"
    assert abs(edu["numerator"] - sum(4 * int(c[-3:]) for c in codes if c != "047002")) < 1e-9
    own = b["ownRevenueShare"]["italy"]
    assert own["value"] is not None and abs(own["value"] - own["numerator"] / own["denominator"] * 100) < 1e-12
    assert set(snap["missingRegions"]) == set(ob.REGIONS) - {"01", "09"} and snap["towns"]["046018"]["population"] == pop["046018"]
    # Senza il Piemonte l'Italia scende sotto il 90%: valore non pubblicato, copertura dichiarata.
    low = ob.build_snapshot(2025, fetcher_for({"TOSCANA": regions["TOSCANA"]}), published, towns)["benchmarks"]["fcdePerResident"]["italy"]
    assert low["value"] is None and "soglia" in low["reason"]
    # Un valore pubblico diverso esclude quell'indicatore dal confronto (motivo dichiarato); se sono molti, si ferma tutto.
    bad = {k: dict(v) for k, v in published.items()}
    bad["fcdePerResident"]["046030"] += 0.01
    one = ob.build_snapshot(2025, fetcher_for(regions), bad, towns)
    assert one["benchmarks"]["fcdePerResident"]["tuscany"]["value"] is None and "Stazzema" in one["blocked"]["fcdePerResident"][0]
    assert one["benchmarks"]["ownRevenueShare"]["tuscany"]["value"] is not None
    for key in list(bad)[:12]:
        bad[key]["046033"] += 1
    try:
        ob.build_snapshot(2025, fetcher_for(regions), bad, towns)
    except ob.BenchmarkError:
        pass
    else:
        raise AssertionError("riconciliazione 7/7 non applicata")


def source_probe_cases(tmp: Path) -> None:
    """Sonda generica: un foglio Excel riporta intestazioni e righe dei Comuni della Versilia."""
    import io as _io
    from openpyxl import Workbook
    import probe_source_files as probe

    wb = Workbook(); ws = wb.active
    for row in (["PRO_COM", "Nome"], [1001, "Agliè"], ["046018", "Massarosa"]):
        ws.append(row)
    buf = _io.BytesIO(); wb.save(buf)
    sheets = probe.workbook(buf.getvalue())["sheets"]
    assert sheets[0]["head"][2] == ["046018", "Massarosa"] and sheets[0]["rows"] == 3
    table = probe.csv_table("COD;Comune;Val\n001001;Agliè;1\n46033;VIAREGGIO;2\n".encode())
    assert table["separator"] == ";" and table["rows"] == 3 and table["hits"] == [[3, ["46033", "VIAREGGIO", "2"]]]
    assert probe.csv_table("U;V\nLU033X;1\nPE007Y;2\n".encode(), r"^LU0(05|13|18|24|28|30|33)")["hits"] == [[2, ["LU033X", "1"]]]
    orig_fetch = probe.fetch
    def big(url, data=None):
        raise probe.TooLarge(10**9, b"PK\x03\x04xx", "application/zip")
    probe.fetch = big
    try:
        out = probe.analyse("https://a.it/f.zip", None)
        assert out["tooLarge"] and out["bytesTotal"] == 10**9 and out["headText"] is None, out
        import zipfile as _zf
        zbuf = _io.BytesIO()
        with _zf.ZipFile(zbuf, "w", _zf.ZIP_DEFLATED) as z:
            z.writestr("dati.csv", "ITTER107;Territorio;Value\n046018;Massarosa;1\n" * 50)
        assert probe.zip_head(zbuf.getvalue()[:300])["text"].startswith("ITTER107;Territorio;Value"), probe.zip_head(zbuf.getvalue()[:300])
        import contextlib as _cl
        scan = probe.scan_large_zip("https://a.it/f.zip", r"^046018", opener_get=lambda u: _cl.closing(_io.BytesIO(zbuf.getvalue())))
        # Tempo esaurito: stato registrato, nessuna eccezione che faccia scadere il workflow.
        late = probe.scan_large_zip("https://a.it/f.zip", r"^046018", opener_get=lambda u: _cl.closing(_io.BytesIO(zbuf.getvalue())), deadline=-1)
        # Solo il membro scelto: gli altri CSV dell'archivio non vengono letti.
        only = probe.scan_large_zip("https://a.it/f.zip", r"^046018", opener_get=lambda u: _cl.closing(_io.BytesIO(zbuf.getvalue())), member=r"nessuno")
        assert only == {}, only
        assert late["error"].startswith("tempo scaduto") and late["bytesDownloaded"] > 0, late
        member = scan["dati.csv"]
        assert member["header"] == ["ITTER107", "Territorio", "Value"] and member["rows"] == 99 and len(member["hits"]) == 50, member
        assert member["distinct"]["ITTER107"] == {"046018": 50, "ITTER107": 49}, member["distinct"]
    finally:
        probe.fetch = orig_fetch
    probe.fetch = lambda url, data=None: (b'x="/api/v1/stats";y="https://a.it/api/v1/stats";z="/api/v1/stats"', "application/javascript")
    try:
        assert probe.analyse("https://a.it/static/main.js", None, match=r"(?:https?://[^\"]+)?/api/[^\"]+")["matches"] == ["/api/v1/stats", "https://a.it/api/v1/stats"]
    finally:
        probe.fetch = orig_fetch
    # PDF: testo per pagina (qui una pagina vuota); collegamento con spazi codificato prima della richiesta.
    from pypdf import PdfWriter
    pbuf = _io.BytesIO(); w = PdfWriter(); w.add_blank_page(width=100, height=100); w.write(pbuf)
    probe.fetch = lambda url, data=None: (pbuf.getvalue(), "application/pdf")
    try:
        out = probe.analyse("https://a.it/r.pdf", None, match=r"x")
        assert out["pdfPages"] == [""] and out["matches"] == [] and out["pdfLayout"] == [""], out
    finally:
        probe.fetch = orig_fetch
    # Pagina generica (XML/HTML) con espressione: occorrenze uniche su tutto il documento, oltre il testo troncato.
    probe.fetch = lambda url, data=None: (b'<a id="DICA_X"/><a id="DCSP_Y"/><a id="DICA_X"/>' + b" " * 20000 + b'<a id="DICA_Z"/>', "application/xml")
    try:
        assert probe.analyse("https://a.it/dataflow", None, match=r'id="DICA_[A-Z]+"')["matches"] == ['id="DICA_X"', 'id="DICA_Z"']
    finally:
        probe.fetch = orig_fetch
    seen_urls = []
    class _Resp(_io.BytesIO):
        headers = {"Content-Type": "text/html"}
    orig_opener = probe.OPENER
    probe.OPENER = type("O", (), {"open": lambda self, req, timeout=0: (seen_urls.append(req.full_url), _Resp(b"ok"))[1]})()
    try:
        assert probe.fetch("http://a.it/documents/1/Censimento agricoltura 2010/0a?x=1%20") == (b"ok", "text/html")
        assert seen_urls == ["http://a.it/documents/1/Censimento%20agricoltura%202010/0a?x=1%20"], seen_urls
    finally:
        probe.OPENER = orig_opener


def climate_reference_cases() -> None:
    """Clima, riferimento di contesto: frasi delle fonti lette come scritte, valori univoci, Versilia dalle serie del sito."""
    import json as _json
    import tempfile as _tempfile
    import climate_reference as cr

    pages = {
        cr.ISPRA_T: "<p>Nel 2025 l&rsquo;anomalia, rispetto alla media climatologica 1991-2020, della temperatura media in "
                    "Italia (+1,03\u00a0°C) è stata superiore a quella globale.</p>",
        cr.ISPRA_CLIMA: "<p>Nel 2025 le precipitazioni cumulate annuali in Italia sono state complessivamente prossime alla media "
                        "climatologica 1991-2020 (+1%).</p>",
        cr.SNPA: b"%PDF-snpa",
        cr.LAMMA: b"%PDF-lamma",
    }
    pdf = {
        b"%PDF-snpa": ["Il 2025 si colloca al quarto posto della serie anche per l\u2019anomalia della temperatura massima \n"
                       "(+1.01 °C) e al terzo posto per l\u2019anomalia di temperatura minima (+1.05 °C).",
                       "Il 2025 si colloca al quarto posto della serie anche per l'anomalia della temperatura massima "
                       "(+1.01 °C) e al terzo posto per l'anomalia di temperatura minima (+1.05 °C), dopo il record"],
        b"%PDF-lamma": ["Il 2025 è risultato in Toscana il\nquarto anno più caldo a partire dal\n1955. L'anomalia di temperatura\n"
                        "media, rispetto al periodo 1991-\n2020, è stata di +1.11°C. \nStesso andamento per l\u2019anomalia\n"
                        "delle temperature minime (+1.10 °C)\ne delle massime (+1.14 °C).",
                        "2025: piogge sopra media \n+20%\ntotale\nToscana", "+20% totale Toscana"],
    }
    fetch = lambda url: pages[url] if isinstance(pages[url], bytes) else pages[url].encode()
    snap = cr.build_snapshot(fetch, lambda data: pdf[data])
    got = {k: (v["tuscany"]["value"], v["italy"]["value"]) for k, v in snap["indicators"].items()}
    assert got == {"climateTemperatureTrend50y": (1.11, 1.03), "climatePrecipitationTrend50y": (20.0, 1.0),
                   "climateTminTrend": (1.10, 1.05), "climateTmaxTrend": (1.14, 1.01)}, got
    assert snap["indicators"]["climatePrecipitationTrend50y"]["unit"] == "percent" and snap["qualityGate"]["status"] == "PASS"
    # Due valori diversi per la stessa frase, frase assente, valore implausibile: nessuno snapshot.
    for broken in (["2025: piogge sopra media +20% totale Toscana", "2025: piogge sopra media +21% totale Toscana"],
                   ["Stesso andamento per l'anomalia delle temperature minime (+1.10 °C)"],
                   ["2025: piogge sopra media +920% totale Toscana"]):
        bad = {**pdf, b"%PDF-lamma": pdf[b"%PDF-lamma"][:1] + broken}
        try:
            cr.build_snapshot(fetch, lambda data: bad[data])
            raise AssertionError(f"riferimento clima accettato con {broken}")
        except cr.ClimateReferenceError:
            pass
    # Versilia: media semplice delle anomalie comunali 2025 sul 1991–2020 della stessa serie; serie incompleta rifiutata.
    years = list(range(1991, 2026))
    towns = {f"T{i}": {"years": years, "temperature": [10.0 + i] * 30 + [10.0] * 4 + [11.0 + i + i / 10]} for i in range(7)}
    with _tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "data").mkdir()
        (root / "data/clima.json").write_text(_json.dumps({"municipalities": towns}), encoding="utf-8")
        metric = {"meta": {}, "dataStorage": {"type": "external-climate", "path": "data/clima.json", "seriesKey": "temperature"}}
        cr.apply_benchmark("climateTemperatureTrend50y", metric, snap, cr.BENCHMARK, root)
        context = metric["meta"]["contextBenchmark"]
        assert abs(context["versilia"]["value"] - 1.3) < 1e-9, context  # (1.0 + 1.1 + … + 1.6) / 7
        assert context["tuscany"]["value"] == 1.11 and context["italy"]["url"] == cr.ISPRA_T and "metodi propri" in context["note"]
        towns["T3"]["temperature"][5] = None
        (root / "data/clima.json").write_text(_json.dumps({"municipalities": towns}), encoding="utf-8")
        try:
            cr.apply_benchmark("climateTemperatureTrend50y", metric, snap, cr.BENCHMARK, root)
            raise AssertionError("serie comunale incompleta accettata")
        except cr.ClimateReferenceError:
            pass
        wrong = {"meta": {}, "dataStorage": {**metric["dataStorage"], "seriesKey": "tmin"}}
        try:
            cr.apply_benchmark("climateTemperatureTrend50y", wrong, snap, cr.BENCHMARK, root)
            raise AssertionError("seriesKey diversa accettata")
        except cr.ClimateReferenceError:
            pass


def bathing_quality_cases() -> None:
    """Classificazione di balneazione: numeri alle classi dalla posizione rispetto ai km, riga Totale come verifica,
    righe incollate dei laghi interni, Lucca 2024/2025 e frase di sintesi toscana come riscontri."""
    import bathing_quality_history as bq

    def row(prov, town, km, ecc="", buono="", areas=""):
        return f"{prov:<12}{town:<26}{areas:>4}{km:>10}{ecc:>12}{buono:>10}"

    def page(year, rows, total, areas_col=False):
        head = " " * 52 + ("    " if areas_col else "") + "  Eccellente     Buono     Sufficiente    Scarso"
        body = "\n".join(rows)
        return f"Qualità delle aree di balneazione {year}\n\n{head}\n{body}\n\n{total}\n\nNote:\n(1) dati 2021-2024"

    def pages(exc):
        out = []
        for i, year in enumerate((2024, 2023, 2022)):
            v = exc[i]
            rows = [row("MASSA", "Carrara", "1,66", "2", "1"),
                    row("LUCCA", "Pietrasanta", "4,75", str(v), str(9 - v)),
                    row("", "Forte dei Marmi", "5,20", "3"), row("", "Camaiore", "3,24", "2", "1"),
                    row("", "Viareggio", "7,43", "5", "1"),
                    row("FIRENZE", "Barberino di Mugello2", "1,09", "3") + "Signa2" + " " * 20 + "0,33" + " " * 11 + "1"]
            total = f"{'':<12}{'Totale':<26}    620,81   {2 + v + 3 + 2 + 5 + 3 + 1}  {1 + 9 - v + 1 + 1}  0  0"
            out.append(page(year, rows, total))
        out.append("Qualità delle aree di balneazione 2019\n  Eccellente Buono Sufficiente Scarso\n Totale 599,8 265 198 7 1 1")
        return out

    year, towns = bq.read_page(pages([5, 7, 6])[0])
    assert year == 2024 and towns["pietrasanta"] == {"excellent": 5, "good": 4, "sufficient": 0, "poor": 0, "total": 9}, towns
    assert towns["signa"]["total"] == 1 and towns["barberino di mugello"]["excellent"] == 3, towns
    history, stopped = bq.read_history(pages([5, 7, 6]))
    assert sorted(history) == [2022, 2023, 2024] and stopped["page"] == 4, (sorted(history), stopped)
    import re as _re
    bad = _re.sub(r"(620,81\s+)(\d+)", lambda m: m.group(1) + str(int(m.group(2)) + 1), pages([5, 7, 6])[0])
    assert bad != pages([5, 7, 6])[0]
    try:
        bq.read_page(bad)
        raise AssertionError("riga Totale non verificata")
    except bq.BathingQualityError:
        pass
    report = ("con il 92,8% delle aree (257 su 277) ed il 97,5% dei km di costa controllati che si colloca "
              "Tabella 26 – classe Massa Carrara 17 15 2 17 14 3 Lucca 21 15 6 21 14 6 1 Pisa 14 13 14 14 "
              "Totale 277 260 16 0 1 277 257 18 1 1 93,8% "
              "Tabella 27 – km Lucca 20,6 19,4 1,2 20,6 18,8 1,5 0,3 Totale 620,8 606,7 13,6 0,5 620,8 605,1 12,2 3,1 0,3 97,7%")
    pub = {"046005": {"excellent": 2, "total": 3}, "046013": {"excellent": 3, "total": 3},
           "046024": {"excellent": 4, "total": 9}, "046033": {"excellent": 5, "total": 6}}
    pdfs = {bq.HISTORY_PDF: b"%PDF-h", bq.REPORT_PDF: b"%PDF-r"}
    snap = bq.build_snapshot(pdfs.__getitem__, lambda d: pages([5, 7, 6]), lambda d: [report], pub, 2025)
    assert snap["years"] == [2022, 2023, 2024, 2025] and snap["towns"]["046024"]["2025"] == {"excellent": 4, "total": 9}
    assert snap["towns"]["046024"]["2023"] == {"excellent": 7, "total": 9}
    series, bench = bq.split(snap)
    assert abs(bench["tuscany"]["areas"] - 257 / 277 * 100) < 1e-9 and abs(bench["tuscany"]["kilometres"] - 605.1 / 620.8 * 100) < 1e-9
    # Lucca 2024 diversa dal PDF storico (15 = 2 + 5 + 3 + 5): fermo.
    for wrong in (pages([6, 7, 6]), ):
        try:
            bq.build_snapshot(pdfs.__getitem__, lambda d: wrong, lambda d: [report], pub, 2025)
            raise AssertionError("Lucca 2024 non verificata")
        except bq.BathingQualityError:
            pass
    try:
        bq.build_snapshot(pdfs.__getitem__, lambda d: pages([5, 7, 6]), lambda d: [report.replace("(257 su 277)", "(256 su 277)")], pub, 2025)
        raise AssertionError("frase di sintesi non verificata")
    except bq.BathingQualityError:
        pass
    parts = lambda v: [{"key": "areas", "label": "Aree eccellenti", "selectorLabel": "Aree", "value": v},
                       {"key": "kilometres", "label": "Costa classificata eccellente", "selectorLabel": "km di costa", "value": 90.0}]
    metric = {"meta": {"year": "2025"}, "method": {}, "rows": [
        {"town": "Massarosa", "code": "046018", "notApplicable": True, "parts": parts(None)},
        *({"town": c, "code": c, "parts": parts(pub[c]["excellent"] / pub[c]["total"] * 100)} for c in pub)]}
    bq.apply({bq.METRIC: metric}, series, bq.SNAPSHOT)
    pie = metric["rows"][3]
    assert pie["componentSeries"] == {"Aree": {"years": [2022, 2023, 2024, 2025], "values": [6 / 9 * 100, 7 / 9 * 100, 5 / 9 * 100, 4 / 9 * 100]}}
    assert "series" not in pie and "componentSeries" not in metric["rows"][0]
    bq.apply_benchmark(bq.METRIC, metric, bench, "x.json")
    b = metric["meta"]["benchmark"]
    assert b["parts"]["tuscany"] == [bench["tuscany"]["areas"], bench["tuscany"]["kilometres"]] and b["italy"] is None and "257 aree" in b["note"]
    metric["rows"][3]["parts"][0]["value"] = 50.0
    try:
        bq.apply({bq.METRIC: metric}, series, bq.SNAPSHOT)
        raise AssertionError("anno pubblicato non verificato")
    except bq.BathingQualityError:
        pass


def agri2010_cases() -> None:
    """Censimento 2010: righe dei totali lette una volta sola, aziende con SAU = aziende − classe HE_0, riscontro sui totali
    pubblicati di Toscana e Italia; la serie 2010–2020 si appoggia al valore 2020 pubblicato."""
    import re as _re
    import agri2010_history as ag

    def line(code, kind, value, sau="TOT"):
        return [code, kind, "ALL", "TOT", sau, "TOT", "TOT", "TOT", "ALL", "TOT", "TOT", "ALL", "TOTAL", "2010", str(value), " "]
    data = {"046005": (778, 1, 1116.77), "046013": (19, 0, 42.87), "046018": (318, 3, 1236.95), "046024": (260, 0, 486.58),
            "046028": (175, 0, 344.92), "046030": (111, 1, 318.98), "046033": (266, 6, 525.1),
            "ITE1": (72686, 206, 754344.83), "IT": (1620884, 0, 12856047.82)}
    rows = []
    for code, (ho, zero, aru) in data.items():
        rows += [line(code, "HO", ho), line(code, "ARU", aru)] + ([line(code, "HO", zero, "HE_0")] if zero else [])
    pat = _re.compile(ag.pattern())
    noise = [line("046005", "HO", 5, "HE1-1_99"), line("046005", "ART", 9), ["046005", "HO", "ALL", "TOT", "TOT", "TOT", "X11"] + ["TOT"] * 6 + ["2010", "3", " "]]
    assert all(pat.search("|".join(r)) for r in rows) and not any(pat.search("|".join(r)) for r in noise)
    scan = lambda url, match, member: {"DICA_NOTGEN-data.csv": {"rows": 27092310, "hits": rows}} if member == ag.MEMBER else {}
    snap = ag.build_snapshot(scan)
    assert snap["towns"]["046018"] == {"farms": 318, "farmsWithSau": 315, "sauCenterHa": 1236.95}, snap["towns"]["046018"]
    assert snap["towns"]["046013"]["farmsWithSau"] == 19 and snap["years"] == [2010, 2020]
    for broken in (rows + [line("046005", "HO", 779)], [r for r in rows if r[0] != "046030"],
                   [line("IT", "HO", 1620885) if r[0] == "IT" and r[1] == "HO" and r[4] == "TOT" else r for r in rows]):
        try:
            ag.build_snapshot(lambda u, m, mem: {"x.csv": {"rows": 1, "hits": broken}})
            raise AssertionError("totali 2010 non verificati")
        except ag.Agri2010Error:
            pass
    for incomplete in ({"error": "tempo scaduto durante lo scaricamento"}, {"x.csv": {"rows": 1, "hits": rows, "partial": "tempo"}}):
        try:
            ag.build_snapshot(lambda u, m, mem: incomplete)
            raise AssertionError("lettura incompleta accettata")
        except ag.Agri2010Error:
            pass
    metrics = {k: {"meta": {"year": "2020"}, "method": {}, "rows": [{"town": c, "code": c, "value": v, "year": 2020}
                                                                    for c, v in (("046018", 192 if k == "agriculturalFarms" else 5.16),)]}
               for k in ag.METRICS}
    snap["towns"] = {"046018": snap["towns"]["046018"]}
    ag.apply(metrics, snap, ag.SNAPSHOT)
    assert metrics["agriculturalFarms"]["rows"][0]["series"] == {"years": [2010, 2020], "values": [318, 192]}
    assert metrics["averageAgriculturalFarmSize"]["rows"][0]["series"]["values"] == [1236.95 / 315, 5.16]


def agri2010_territory_cases() -> None:
    """Censimento 2010, SAU per localizzazione (UTILTERRUBI, ALA = AUC) e superficie irrigata per centro (IRRIGATFG):
    righe dei totali, riscontro su Italia (e Toscana entro l'1%), serie 2010–2020 sul valore 2020 pubblicato."""
    import re as _re
    import agri2010_territory as at

    def sau_line(code, kind, value, flags=("9", "9"), use="AREAUTI"):
        return [code, "ARM", kind, "TOT", "TOT", "TOT", "TOT", *flags, use, "2010", str(value), " "]

    def irr_line(code, value, kind="IA", tenure="ALL"):
        return [code, kind, "FIATED", "TOT", "TOT", "TOT", "TOT", "TOT", tenure, "ALL", "TOT", "ALL", "ALL", "2010", str(value), " "]
    sau = {"046005": 1063.37, "046013": 39.24, "046018": 1151.93, "046024": 510.17, "046028": 282.63, "046030": 399.34,
           "046033": 414.08, "ITE1": 757431.01, "IT": 12856047.82}
    irr = {"046005": 199.39, "046013": 2.94, "046018": 172.93, "046024": 19.16, "046028": 13.02, "046030": 1.75,
           "046033": 162.24, "ITE1": 32521.76, "IT": 2418920.7}
    crops = {"046005": (351.22, 28.29, 175.07), "046013": (26.8, 0.09, 9.68), "046018": (734.08, 14, 60.91),
             "046024": (232.1, 23.08, 68.87), "046028": (39.32, 1.78, 28.42), "046030": (59.87, 0.73, 101.18),
             "046033": (371.35, 5.26, 15.2), "ITE1": (481924.21, 60202.46, 95580.28), "IT": (7009310.69, 664296.18, 3434073.04)}
    sau_rows = [sau_line(c, k, v) for c, v in sau.items() for k in ("ALA", "AUC")]
    sau_rows += [sau_line(c, k, v, use=u) for c, vs in crops.items() for u, v in zip(("ARLAND", "VINEY", "PGRAPM"), vs)
                 for k in ("AUC", "ALA")]
    irr_rows = [irr_line(c, v) for c, v in irr.items()]
    ps, pi = _re.compile(at.sau_pattern()), _re.compile(at.irr_pattern())
    assert all(ps.search("|".join(r)) for r in sau_rows) and all(pi.search("|".join(r)) for r in irr_rows)
    sau_noise = [sau_line("046018", "AUOC", 1001.14), sau_line("046018", "ALA", 986.83, ("1", "9")),
                 sau_line("046018", "ALA", 336.89, use="PCROV"), sau_line("046018", "ALA", 15895, use="OLIV"),
                 sau_line("046018", "AUOC", 734.08, use="ARLAND"), ["046018", "AU", "ALA", "TOT", "TOT", "TOT", "TOT", "9", "9", "AREAUTI", "2010", "345", " "]]
    irr_noise = [irr_line("046018", 50, tenure="OO"), irr_line("046018", 300, kind="HO")]
    assert not any(ps.search("|".join(r)) for r in sau_noise) and not any(pi.search("|".join(r)) for r in irr_noise)

    def scan_for(srows, irows):
        return lambda url, match, member: {"x.csv": {"rows": 7, "hits": srows if "UTILTERRUBI" in url else irows}}
    snap = at.build_snapshot(scan_for(sau_rows, irr_rows))
    assert snap["towns"]["046018"] == {"sauLocalizedHa": 1151.93, "irrigatedHa": 172.93,
                                       "cropsHa": {"ARLAND": 734.08, "VINEY": 14.0, "PGRAPM": 60.91}}, snap["towns"]["046018"]
    assert snap["checks"]["IT"]["irrigatedHa"] == 2418920.7 and snap["years"] == [2010, 2020]
    broken_sau = (sau_rows + [sau_line("046005", "ALA", 1)], [r for r in sau_rows if not (r[0] == "046030" and r[2] == "AUC" and r[9] == "AREAUTI")],
                  [sau_line("046024", "AUC", 511) if r[0] == "046024" and r[2] == "AUC" and r[9] == "AREAUTI" else r for r in sau_rows],
                  [sau_line("IT", r[2], 12856100) if r[0] == "IT" and r[9] == "AREAUTI" else r for r in sau_rows],
                  [sau_line("ITE1", r[2], 770000) if r[0] == "ITE1" and r[9] == "AREAUTI" else r for r in sau_rows],
                  [r for r in sau_rows if not (r[0] == "046013" and r[9] == "VINEY" and r[2] == "ALA")],
                  [sau_line("046030", r[2], 0.74, use="VINEY") if r[0] == "046030" and r[9] == "VINEY" and r[2] == "AUC" else r
                   for r in sau_rows],
                  [sau_line("IT", r[2], 7010000, use="ARLAND") if r[0] == "IT" and r[9] == "ARLAND" else r for r in sau_rows],
                  [sau_line("046013", r[2], 30, use="ARLAND") if r[0] == "046013" and r[9] == "ARLAND" else r for r in sau_rows])
    broken_irr = (irr_rows + [irr_line("046013", 3)], [r for r in irr_rows if r[0] != "046028"],
                  [irr_line("IT", 2418000) if r[0] == "IT" else r for r in irr_rows])
    for srows, irows in [(b, irr_rows) for b in broken_sau] + [(sau_rows, b) for b in broken_irr]:
        try:
            at.build_snapshot(scan_for(srows, irows))
            raise AssertionError("totali 2010 territoriali non verificati")
        except at.Agri2010TerritoryError:
            pass
    for incomplete in ({"error": "tempo scaduto durante lo scaricamento"}, {"x.csv": {"rows": 1, "hits": sau_rows, "partial": "tempo"}}):
        try:
            at.build_snapshot(lambda u, m, mem: incomplete)
            raise AssertionError("lettura incompleta accettata")
        except at.Agri2010TerritoryError:
            pass
    metrics = {k: {"meta": {"year": "2020"}, "method": {}, "rows": [{"town": "Massarosa", "code": "046018", "year": 2020,
                                                                     "value": 1370.61 if k == "agriculturalUsedArea" else 241.67}]}
               for k in at.METRICS}
    parts = lambda vals: [{"key": k, "value": v} for k, v in zip(("ARLAND", "OLIVOOILTR", "OLIVTTR", "VINEY", "PGRAPM"), vals)]
    metrics["cropProfile"] = {"meta": {"year": "2020", "compositeType": "agricultureProfile"}, "method": {}, "rows": [
        {"town": "Massarosa", "code": "046018", "value": 1370.61, "parts": parts((888.46, 165.77, 0.23, 4.09, 274.85))},
        {"town": "Forte dei Marmi", "code": "046013", "value": 19.29, "parts": parts((0.83, 0.6, None, None, 16.92))}]}
    at.apply(metrics, snap, at.SNAPSHOT)
    crop_rows = metrics["cropProfile"]["rows"]
    assert crop_rows[0]["componentSeries"] == {"ARLAND": {"years": [2010, 2020], "values": [734.08, 888.46]},
                                               "VINEY": {"years": [2010, 2020], "values": [14.0, 4.09]},
                                               "PGRAPM": {"years": [2010, 2020], "values": [60.91, 274.85]}}, crop_rows[0]
    assert set(crop_rows[1]["componentSeries"]) == {"ARLAND", "PGRAPM"} and all("series" not in r for r in crop_rows)
    assert "non disponibile alla fonte" in metrics["cropProfile"]["method"]["historyNote"]
    old = {k: v for k, v in snap.items()}
    old["towns"] = {c: {k: v for k, v in t.items() if k != "cropsHa"} for c, t in snap["towns"].items()}
    metrics.pop("cropProfile")
    at.apply(metrics, old, at.SNAPSHOT)  # snapshot senza colture (schema 1): solo SAU e irrigata
    assert metrics["agriculturalUsedArea"]["rows"][0]["series"] == {"years": [2010, 2020], "values": [1151.93, 1370.61]}
    assert metrics["irrigatedAgriculturalArea"]["rows"][0]["series"]["values"] == [172.93, 241.67]
    assert "cautela" in metrics["irrigatedAgriculturalArea"]["method"]["historyNote"]


def lotto6_environment_cases() -> None:
    """Lotto 6 ambiente: lettori ARPAT, Foreste in Comune, ISPRA litorale e IdroGEO su file sintetici e ancore ufficiali."""
    import io as _io
    import json as _json
    import bathing_history as bh
    import forest_benchmark as fb
    import idrogeo_benchmark as ib
    import shoreline_benchmark as sb
    from openpyxl import Workbook

    # ARPAT: link con spazio finale, punto delle migliaia, solo MARE, deduplica, limiti 200/500.
    page = ('<a href="/app/uploads/x/dati-balneazione-2024-lu.csv%20">CSV</a>'
            '<a href="https://www.arpat.toscana.it/app/uploads/2026/05/dati-balneazione-2025-lu.csv">CSV</a>')
    assert bh.links(page) == {2024: {"lu": "https://www.arpat.toscana.it/app/uploads/x/dati-balneazione-2024-lu.csv"},
                              2025: {"lu": "https://www.arpat.toscana.it/app/uploads/2026/05/dati-balneazione-2025-lu.csv"}}
    assert bh.count("1.354") == 1354 and bh.count("10") == 10 and bh.count("") is None
    head = ("Anno;Prov.;Comune;Mare-Lago;Tipo area;Codice area;Denominazione area;Data;Rout. Suppl.;Operatore enteroc.;"
            "Enteroc. intest. (MPN/100ml);Operatore E. coli;Escherichia coli (MPN/100ml)")
    rows = ["2.025;LU;VIAREGGIO;MARE;A;IT1;X;01/06/2025;Routinario;=;300;<;10",
            "2.025;LU;VIAREGGIO;MARE;A;IT1;X;01/06/2025;Routinario;=;300;<;10",
            "2.025;LU;VIAREGGIO;MARE;A;IT1;X;02/06/2025;Supplettivo;<;10;=;1.354",
            "2.025;LU;VIAREGGIO;MARE;A;IT1;X;03/06/2025;Routinario;=;200;=;500",
            "2.025;LU;CAMAIORE;LAGO;A;IT2;Y;01/06/2025;Routinario;=;900;=;900"]
    items = bh.samples(("\n".join([head] + rows) + "\n").encode("cp1252"))
    assert bh.tally(items) == {"all": [2, 3], "routine": [1, 2], "supplementary": [1, 1]}, bh.tally(items)
    bad = rows[:1] + ["2.025;LU;VIAREGGIO;MARE;A;IT1;X;01/06/2025;Routinario;<;10;<;10"]
    try:
        bh.samples(("\n".join([head] + bad) + "\n").encode("cp1252"))
        raise AssertionError("campione duplicato con esiti diversi accettato")
    except bh.BathingError:
        pass

    # ARPAT, stagioni vecchie: foglio Excel col nome .csv letto come il CSV (interi senza «.0»).
    wb_b = Workbook(); ws_b = wb_b.active
    ws_b.append(["Provincia", "Comune", "Mare/Lago", "Codice area", "Data", "Rout./Suppl.", "Operatore enterococchi",
                 "Enterococchi", "Operatore E. coli", "Escherichia coli"])
    ws_b.append(["LU", "VIAREGGIO", "MARE", "IT009046033001", 45000.0, "Routine", "", 210.0, "", 10.0])
    ws_b.append(["LU", "VIAREGGIO", "MARE", "IT009046033001", 45010.0, "Routine", "<", 10.0, "", 1354.0])
    ws_b.append(["LU", "VIAREGGIO", "MARE", "IT009046033001", 45020.0, "Routine", "", 20.0, "", 30.0])
    b_b = _io.BytesIO(); wb_b.save(b_b)
    assert [x["bad"] for x in bh.samples(b_b.getvalue())] == [True, True, False]
    # ARPAT 2023: foglio con un'intera riga CSV (virgole) in una sola cella.
    wb_c = Workbook(); ws_c = wb_c.active
    ws_c.append(['Prov.,"Comune","Mare-Lago","Codice area","Data","Rout. Suppl.","Operatore enterococchi","Enterococchi","Operatore E. coli","Escherichia coli"'])
    ws_c.append(['LU,"VIAREGGIO","MARE","A","01/06/2023","Routine","","250","","10"'])
    ws_c.append(['LU,"VIAREGGIO","MARE","A","08/06/2023","Routine","","10","","10"'])
    b_c = _io.BytesIO(); wb_c.save(b_c)
    assert [x["bad"] for x in bh.samples(b_c.getvalue())] == [True, False]
    # ARPAT 2022: virgolette rimaste dentro le celle.
    wb_q = Workbook(); ws_q = wb_q.active
    ws_q.append(['"Prov."', '"Comune"', '"Mare-Lago"', '"Codice area"', '"Data"', '"Rout. Suppl."', '"Operatore enterococchi"',
                 '"Enterococchi"', '"Operatore E. coli"', '"Escherichia coli"'])
    ws_q.append(['"LU"', '"VIAREGGIO"', '"MARE"', '"A"', '"01/06/2022"', '"Routine"', '""', '"10"', '""', '"600"'])
    ws_q.append(['LU', 'VIAREGGIO', 'MARE', 'A', '02/06/2019', 'S', '', '10', '', '20'])  # 2019: tipo «R»/«S»
    b_q = _io.BytesIO(); wb_q.save(b_q)
    assert bh.samples(b_q.getvalue()) == [{"town": "VIAREGGIO", "prov": "LU", "kind": "routine", "bad": True},
                                          {"town": "VIAREGGIO", "prov": "LU", "kind": "supplementary", "bad": False}]
    # Foreste in Comune: somme degli ettari, Comune ripetuto rifiutato.
    def forest_wb(extra=()):
        wb = Workbook(); ws = wb.active; ws.title = "NAZIONALE"
        ws.append(["PRO_COM", "(PRO_COM)", "COMUNE", "PROVINCIA", "REGIONE", "AREA_COM.(HA)", "SUP.FOR.COM.(HA)", "IND.BOS.(%)"])
        ws.append([46005, 46005, "Camaiore", "Lucca", "Toscana", 100.0, 50.0, 50.0])
        ws.append([1001, 1001, "Agliè", "Torino", "Piemonte", 300.0, 30.0, 10.0])
        for r in extra:
            ws.append(r)
        b = _io.BytesIO(); wb.save(b); return b.getvalue()
    rows_f = fb.parse(forest_wb())
    assert [r["code"] for r in rows_f] == ["046005", "001001"] and rows_f[0]["forest"] == 50.0
    # Righe senza superfici: escluse e registrate fino all'1%, oltre il file è rifiutato.
    filler = [[2000 + i, 2000 + i, f"C{i}", "X", "Piemonte", 10.0, 1.0, 10.0] for i in range(100)]
    rows_m = fb.parse(forest_wb(filler + [[3001, 3001, "Vuoto", "X", "Piemonte", None, None, None]]))
    assert len(rows_m) == 102 and fb.parse.missing == ["003001"]
    rows_i = fb.parse(forest_wb(filler + [[3002, 3002, "Oltre", "X", "Piemonte", 10.0, 12.0, 120.0]]))
    assert len(rows_i) == 102 and fb.parse.incoherent == ["003002"] and fb.parse.missing == []
    try:
        fb.parse(forest_wb([[3001, 3001, "Vuoto", "X", "Piemonte", None, None, None]]))
        raise AssertionError("troppi Comuni senza superfici accettati")
    except fb.ForestError:
        pass
    try:
        fb.parse(forest_wb([[46005, 46005, "Camaiore", "Lucca", "Toscana", 100.0, 50.0, 50.0]]))
        raise AssertionError("Comune ripetuto accettato")
    except fb.ForestError:
        pass

    # ISPRA Tabella 2: universo = costa mobile = stabile + erosione + avanzamento.
    def shore_wb(stable, modified=126.0):
        wb = Workbook(); ws = wb.active; ws.title = "Tabella 2"
        ws.append(list(sb.HEADER) + [None])
        ws.append([None] * 19)
        ws.append(["Toscana", 653.0, 7.8, 605.5, 92.7, 289.7, 47.8, 375.3, 62.0, 230.0, 38.0, stable, 45.0, modified, 55.0, 60.0, 47.6, 66.0, 52.4])
        ws.append(["Italia", 8341.0, 100, 7534.0, None, 4909.0, None, 4115.0, None, 3419.0, None, 1469.0, None, 1950.0, None, 950.0, None, 1000.0, None])
        b = _io.BytesIO(); wb.save(b); return b.getvalue()
    parsed = sb.parse(shore_wb(104.0))
    assert abs(parsed["toscana"]["shares"][0] - 60 / 230 * 100) < 1e-9 and abs(sum(parsed["italia"]["shares"]) - 100) < 1e-9
    assert parsed["italia"]["analysedKm"] == 1469.0 + 950.0 + 1000.0 and parsed["italia"]["mobileKm"] == 3419.0
    try:
        sb.parse(shore_wb(104.0, modified=140.0))
        raise AssertionError("erosione + avanzamento diverso dalla costa modificata accettato")
    except sb.ShorelineError:
        pass

    # IdroGEO: quote dai campi dell'API; ancore del Rapporto ISPRA sul dissesto idrogeologico (Italia: 6,8 milioni di
    # residenti in pericolosità idraulica media P2 = 11,5%; 1,3 milioni in frana P3+P4 = 2,2%).
    massarosa = _json.loads(_json.loads((ROOT / "data/source-probes/lotto6-idrogeo-comune-46018.json").read_text())["result"]["text"])
    hazard = _json.loads((ROOT / ib.HAZARD).read_text())["hazardsByTown"]["Massarosa"]
    for key in ib.METRICS:
        ib.check_town(hazard, massarosa, key, "Massarosa")
    try:
        ib.check_town(hazard, dict(massarosa, pop_idr_p2=massarosa["pop_idr_p2"] + 1), "floodExposure", "Massarosa")
        raise AssertionError("residenti esposti diversi accettati")
    except ib.IdrogeoError:
        pass
    italy = _json.loads(_json.loads((ROOT / "data/source-probes/lotto6-idrogeo-italia.json").read_text())["result"]["text"])
    assert round(ib.shares(italy, "floodExposure")["parts"]["P2"]["residentsPct"], 1) == 11.5
    assert round(ib.shares(italy, "landslideExposure")["parts"]["P3+P4"]["residentsPct"], 1) == 2.2
    assert round(italy["pop_idr_p2"] / 1e6, 1) == 6.8 and round(italy["popfr_p3p4"] / 1e6, 1) == 1.3


def sdmx_probe_cases() -> None:
    """Sonda SDMX: dimensioni in ordine con i nomi dei codici, righe dei Comuni della Versilia separate."""
    import probe_sdmx as probe

    xml = (b'<m:Structure xmlns:m="m" xmlns:s="s" xmlns:c="c"><s:Codelists><s:Codelist id="CL_AREA">'
           b'<s:Code id="046033"><c:Name xml:lang="it">Viareggio</c:Name></s:Code></s:Codelist></s:Codelists>'
           b'<s:DataStructures><s:DimensionList><s:Dimension id="REF_AREA" position="1"><s:LocalRepresentation>'
           b'<s:Enumeration><Ref id="CL_AREA" class="Codelist"/></s:Enumeration></s:LocalRepresentation></s:Dimension>'
           b'<s:TimeDimension id="TIME_PERIOD" position="2"/></s:DimensionList></s:DataStructures></m:Structure>')
    st = probe.structure(xml)
    assert [d["id"] for d in st["dimensions"]] == ["REF_AREA", "TIME_PERIOD"] and st["codelists"]["CL_AREA"]["046033"] == "Viareggio"
    raw = b"DATAFLOW,REF_AREA,TIME_PERIOD,OBS_VALUE\nX,001001,2024,3\nX,046033,2024,41\n"
    out = probe.summarise(raw, st["codelists"], st["dimensions"])
    assert out["rows"] == 2 and out["versilia"] == [{"DATAFLOW": "X", "REF_AREA": "046033", "TIME_PERIOD": "2024", "OBS_VALUE": "41"}]
    assert {"code": "046033", "rows": 1, "name": "Viareggio"} in out["distinct"]["REF_AREA"]
    listing = (b'<m:Structure xmlns:m="m" xmlns:s="s" xmlns:c="c"><s:Dataflows>'
               b'<s:Dataflow id="117_1035_DF_DCAT_SERVBANC_COM_1" agencyID="IT1" version="1.0"><c:Name xml:lang="it">Servizi bancari - comuni</c:Name></s:Dataflow>'
               b'<s:Dataflow id="22_289_DF_DCIS_POPRES1_1" agencyID="IT1" version="1.0"><c:Name xml:lang="it">Popolazione</c:Name></s:Dataflow>'
               b'</s:Dataflows></m:Structure>')
    assert [f["id"] for f in probe.flows(listing, "bancar")] == ["117_1035_DF_DCAT_SERVBANC_COM_1"]


def bdi_branches_probe_cases() -> None:
    """Sportelli Banca d'Italia: conta le sedi operative nella versione valida al giorno, per Comune e tipo."""
    import probe_bdi_branches as probe

    def r(sede, town, cab, i_op, f_op, i_val="1900-01-01", f_val="9999-12-31", kind="SUCCURSALE"):
        return {"ID_SEDE": sede, "DES_COM_ITA": town, "CAB_COM_ITA": cab, "STATO": "86", "DATA_I_OPER": i_op,
                "DATA_F_OPER": f_op, "DATA_I_VAL": i_val, "DATA_F_VAL": f_val, "DES_TIPO_SEDE": kind}
    table = [r("1", "VIAREGGIO", "24800", "2000-01-01", "9999-12-31", "2000-01-01", "2016-06-30"),
             r("1", "VIAREGGIO", "24800", "2000-01-01", "9999-12-31", "2016-07-01", "9999-12-31"),
             r("2", "VIAREGGIO", "24800", "2000-01-01", "2018-03-01"), r("3", "LUCCA", "13700", "2000-01-01", "9999-12-31")]
    out = probe.count(table, {"24800", "13700"})
    assert out["2017-12-31"]["VIAREGGIO"]["tutte"] == 2 and out["2018-12-31"]["VIAREGGIO"]["tutte"] == 1
    assert out["2018-12-31"]["tuscany"]["tutte"] == 2 and out["2018-12-31"]["italy"]["SUCCURSALE"] == 2


def mef_probe_cases() -> None:
    """Sonda MEF: solo atti comunali DIMUNIC, link con la riga della tabella, testo PDF separato."""
    import probe_mef_fiscal as probe

    page = ('<table><tr><td>46 27-06-2026 TARI</td><td><a href="download_lib.php?key=1&amp;nome=442024_DIMUNIC-16lu26f035d-at2.pdf">'
            'tariffe</a></td></tr><tr><td><a href="download_lib.php?key=2&amp;nome=403132_CIMUNIC-16lu26i622d.pdf">regolamento</a></td></tr></table>'
            '<a href="/export/legenda-note_IMU_TARI.pdf">legenda</a>')
    found = probe.links(page, probe.BASE + "nuova_at/risultato.htm")
    docs = [l for l in found if probe.is_doc(l)]
    assert len(found) == 3 and len(docs) == 1, found
    assert docs[0]["url"].endswith("key=1&nome=442024_DIMUNIC-16lu26f035d-at2.pdf") and docs[0]["row"].startswith("46 27-06-2026 TARI")
    ctx = probe.context("Aree fabbricabili 1,06% Altri fabbricati (fabbricati diversi) 1,14%", r"Altri\s+fabbricati", 0, 60)
    assert ctx and "1,14%" in ctx[0]


def erp_cases(tmp: Path) -> None:
    """Morosità ERP: esercizio nuovo dal prospetto (righe e percentuali riconciliate); esercizio non successivo, riga mancante e percentuale incoerente rifiutati."""
    real_site, real_root, real_text = upd.SITE, upd.ROOT, upd.erp_pdf_text
    (tmp / "data/source-snapshots").mkdir(parents=True)
    upd.SITE, upd.ROOT = tmp / "data/site-data.json", tmp
    upd.SITE.write_text(real_site.read_text(encoding="utf-8"), encoding="utf-8")
    path = upd.load(upd.SITE)["metrics"]["erpArrears"]["meta"]["sourceMeta"]["snapshot"]
    (tmp / path).write_text((real_root / path).read_text(encoding="utf-8"), encoding="utf-8")
    last = upd.load(tmp / path)["scope"]["years"][-1]
    year = last + 1
    rows = ("Camaiore 5.039.222,44 385.582,55 7,65%\nForte Dei Marmi 4.151.908,56 303.196,97 7,30%\nMassarosa 2.184.259,17 73.162,83 3,35%\n"
            "Pietrasanta 7.185.201,31 474.515,31 6,60%\nSeravezza 5.650.196,60\n235.104,29 4,16%\nStazzema 1.074.168,22 47.012,01 4,38%\n"
            "Viareggio 27.984.513,43 2.912.512,45 10,41%")
    text = f"Somme non ancora incassate ...\nCOMUNI EMESSO dal 1/4/2004 al 31/12/{year} MOROSITA’ %\n{rows}\nAltro testo 1.000,00"
    pdf = tmp / "bilancio.pdf"
    pdf.write_bytes(b"%PDF-fixture")
    try:
        upd.erp_pdf_text = lambda body: text
        changes = upd.update_erp_arrears(year, pdf, dry_run=False)
        assert any("Viareggio" in line and "10.41%" in line for line in changes.lines), changes.lines
        site = upd.load(upd.SITE)
        metric = site["metrics"]["erpArrears"]
        new_path = metric["meta"]["sourceMeta"]["snapshot"]
        snap = upd.load(tmp / new_path)
        assert new_path.endswith(f"-{year}.json") and snap["scope"]["years"][-1] == year and metric["meta"]["year"] == str(year)
        assert next(r for r in metric["rows"] if r["code"] == "046030")["value"] == 4.38 and metric["aggregate"]["value"] == 8.32
        assert snap["sourceDocuments"][-1]["sha256"] == upd.hashlib.sha256(b"%PDF-fixture").hexdigest()
        import materialize_erp_arrears_v125 as erp
        assert metric == erp.build_metric(snap)
        upd.SITE.write_text(real_site.read_text(encoding="utf-8"), encoding="utf-8")
        for bad_text, bad_year in ((text, year + 1), (text.replace("Stazzema 1.074.168,22 47.012,01 4,38%", ""), year),
                                   (text.replace("4,38%", "5,38%"), year), (text.replace(f"31/12/{year}", f"31/12/{last}"), year)):
            upd.erp_pdf_text = lambda body, t=bad_text: t
            try:
                upd.update_erp_arrears(bad_year, pdf, dry_run=True)
                raise AssertionError("prospetto ERP non valido accettato")
            except upd.UpdateError:
                pass
    finally:
        upd.SITE, upd.ROOT, upd.erp_pdf_text = real_site, real_root, real_text


def gaia_cases(tmp: Path) -> None:
    """Acqua GAIA: semestre pubblicato ricostruito identico; semestre nuovo accettato; periodo, parametro e semestre precedente rifiutati."""
    real_site, real_root = upd.SITE, upd.ROOT
    (tmp / "data/source-snapshots").mkdir(parents=True)
    upd.SITE, upd.ROOT = tmp / "data/site-data.json", tmp
    upd.SITE.write_text(real_site.read_text(encoding="utf-8"), encoding="utf-8")
    try:
        metric = upd.load(upd.SITE)["metrics"]["drinkingWaterQuality"]
        defs = metric["parameterDefinitions"]
        published = metric["meta"]["year"]
        half, year = published.split("° semestre ")
        current = f"{year}-S{half}"
        following = f"{int(year) + 1}-S1" if half == "2" else f"{year}-S2"

        def pages(name: str, label: str, bump: bool = False, unit: str | None = None,
                  second: dict[str, str] | None = None, extra: bool = False) -> Path:
            folder = tmp / name
            folder.mkdir()
            second = second or {}
            buttons = []
            for row in metric["rows"]:
                for loc in row["localities"]:
                    code2 = second.get(loc["sampleCode"], loc["sampleCode2"])
                    buttons.append(f'<a class="btn btn_localita" data-codice_comune="{upd.GAIA_TOWN[loc["townCode"]]}" '
                                   f'data-codice_prelievo="{loc["sampleCode"]}" data-codice_prelievo1="{code2}" data-codice_area="1">x</a>')
                    cells = "".join(
                        f'<tr><td><span title="{d["description"]}">{d["name"]}</span></td><td>{unit if unit and i == 7 else d["unit"]}</td>'
                        f'<td>{("9.9" if bump and i == 7 else v)}</td><td>{d["reference"]}</td></tr>'
                        for i, (d, v) in enumerate(zip(defs, loc["values"])))
                    # id «campioni» sul contenitore, come nel selettore «#campioni tbody tr» dell'acquisizione storica,
                    # e una tabella estranea dopo che non va letta.
                    html = (f'<main><h4>{loc["title"]}</h4><h6>Periodo di riferimento: {label}</h6>'
                            f'<div id="campioni"><table><thead><tr><th>P</th><th>U</th><th>V</th><th>L</th></tr></thead><tbody>{cells}</tbody></table></div>'
                            f'<table><tr><td>a</td><td>b</td><td>c</td><td>d</td></tr></table></main>')
                    (folder / f"{loc['sampleCode']}_{code2}.html").write_text(html, encoding="utf-8")
            if extra:
                buttons.append('<a class="btn_localita" data-codice_comune="6" data-codice_prelievo="07Z99K99" data-codice_prelievo1="0" data-codice_area="1">x</a>')
            buttons.append('<a class="btn_localita" data-codice_comune="31" data-codice_prelievo="33A02K14" data-codice_prelievo1="0" data-codice_area="4">altro gestore</a>')
            (folder / "index.html").write_text("".join(buttons), encoding="utf-8")
            return folder

        same = upd.update_gaia_water(current, pages("same", published.replace("semestre", "Semestre")), dry_run=True)
        assert same.lines == [], same.lines
        new_label = upd.gaia_label(following).replace("semestre", "Semestre")
        changes = upd.update_gaia_water(following, pages("new", new_label, bump=True, second={"07A07K06": "07A07K99"}), dry_run=False)
        assert any("secondo codice" in line and "07A07K99" in line for line in changes.lines), changes.lines
        assert sum("Nitrato" in line for line in changes.lines) >= 1, changes.lines
        site = upd.load(upd.SITE)
        m2 = site["metrics"]["drinkingWaterQuality"]
        path = upd.GAIA_SNAPSHOT.format(period=following)
        assert m2["meta"]["year"] == upd.gaia_label(following) and m2["meta"]["sourceMeta"]["snapshot"] == m2["method"]["snapshot"] == path
        snap = upd.load(tmp / path)["drinkingWaterQuality"]
        assert [l for r in m2["rows"] for l in r["localities"]] == snap["localities"] and len(snap["localities"]) == 70
        assert all(l["period"] == new_label and l["values"][7] == "9.9" for l in snap["localities"])
        torcigliano = next(l for l in snap["localities"] if l["sampleCode"] == "07A07K06")
        assert torcigliano["sampleCode2"] == "07A07K99" and torcigliano["url"].endswith("/campioni/07A07K06/07A07K99")
        fluoride = next(d for d in defs if d["name"] == "Fluoruro")
        assert upd.gaia_unit_fix("102", fluoride) == "0.102" and upd.gaia_unit_fix("0.105", fluoride) is None
        assert upd.gaia_unit_fix("3.0", fluoride) is None and upd.gaia_unit_fix("5000", fluoride) is None  # superamento vero o incoerente: resta
        upd.SITE.write_text(real_site.read_text(encoding="utf-8"), encoding="utf-8")
        for bad in (lambda: upd.update_gaia_water(following, pages("stale", published.replace("semestre", "Semestre")), dry_run=True),
                    lambda: upd.update_gaia_water(following, pages("unit", new_label, unit="(g/L)"), dry_run=True),
                    lambda: upd.update_gaia_water(f"{int(year) - 1}-S1", pages("old", "1° Semestre " + str(int(year) - 1)), dry_run=True),
                    lambda: upd.gaia_label("2026-S3"),
                    lambda: upd.update_gaia_water(following, pages("extra", new_label, extra=True), dry_run=True),
                    lambda: upd.gaia_parse(b'<h4>-</h4><h6>Periodo di riferimento: 1\xc2\xb0 Semestre 2026</h6><b>Notice</b>',
                                           "1° semestre 2026", defs, "sessione")):
            try:
                bad()
                raise AssertionError("pagine GAIA non valide accettate")
            except upd.UpdateError:
                pass
    finally:
        upd.SITE, upd.ROOT = real_site, real_root


def mim_cases(tmp: Path) -> None:
    """Sedi scolastiche: a.s. pubblicato ricostruito identico; a.s. nuovo accettato; a.s. precedente, altro anno e Comune mancante rifiutati."""
    real_site, real_root = upd.SITE, upd.ROOT
    (tmp / "data/source-snapshots").mkdir(parents=True)
    upd.SITE, upd.ROOT = tmp / "data/site-data.json", tmp
    upd.SITE.write_text(real_site.read_text(encoding="utf-8"), encoding="utf-8")
    try:
        site = upd.load(upd.SITE)
        metric = site["metrics"]["schoolSites"]
        pub = int(metric["meta"]["year"])
        head = "ANNOSCOLASTICO;AREAGEOGRAFICA;REGIONE;PROVINCIA;CODICESCUOLA;DESCRIZIONECOMUNE"

        def registry(year: int, delta: int = 0, drop: str | None = None, other_year: bool = False) -> Path:
            tag = f"{year}{(year + 1) % 100:02d}"
            lines = [head]
            for row in metric["rows"]:
                if row["town"] == drop:
                    continue
                n = row["value"] + (delta if row["town"] == "Viareggio" else 0)
                lines += [f"{tag};CENTRO;TOSCANA;LUCCA;LU{row['code']}{i:03d};{row['town'].upper()}" for i in range(n)]
                lines.append(f"{tag};CENTRO;TOSCANA;LUCCA;LU{row['code']}000;{row['town'].upper()}")  # duplicato
            lines += [f"{tag};CENTRO;TOSCANA;FIRENZE;FI{i:05d};FIRENZE" for i in range(5)]
            lines += [f"{tag};NORD;LOMBARDIA;MILANO;MI{i:05d};MILANO" for i in range(7)]
            if other_year:
                lines.append(f"{year - 1}{year % 100:02d};NORD;LOMBARDIA;MILANO;MIX;MILANO")
            path = tmp / f"SCUANAGRAFESTAT{tag}{year}0901.csv"
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return path

        assert upd.update_mim_schools(pub, registry(pub), dry_run=True).lines == []
        import sys as _sys
        argv = _sys.argv
        _sys.argv = ["update_source_data.py", "mim-schools", "--year", str(pub), "--file", str(registry(pub)), "--dry-run"]
        try:
            assert upd.main() == 0
        finally:
            _sys.argv = argv
        changes = upd.update_mim_schools(pub + 1, registry(pub + 1, delta=-1), dry_run=False)
        assert any("Viareggio" in line for line in changes.lines), changes.lines
        site = upd.load(upd.SITE)
        metric2 = site["metrics"]["schoolSites"]
        vi = next(r for r in metric2["rows"] if r["town"] == "Viareggio")
        old = next(r for r in metric["rows"] if r["town"] == "Viareggio")
        assert vi["value"] == old["value"] - 1 and metric2["meta"]["year"] == str(pub + 1)
        assert metric2["aggregate"]["value"] == sum(r["value"] for r in metric2["rows"])
        snap = upd.load(tmp / f"data/source-snapshots/mim-school-sites-{pub + 1}.json")
        assert snap["tuscany"] == sum(snap["municipal"].values()) + 5 and snap["italy"] == snap["tuscany"] + 7
        for bad in (lambda: upd.update_mim_schools(pub, registry(pub), dry_run=True),
                    lambda: upd.update_mim_schools(pub + 1, registry(pub + 1, drop="Stazzema"), dry_run=True),
                    lambda: upd.update_mim_schools(pub + 1, registry(pub + 1, other_year=True), dry_run=True)):
            try:
                bad()
                raise AssertionError("anagrafe non valida accettata")
            except upd.UpdateError:
                pass
        assert upd.mim_registry_name(2026, b'x SCUANAGRAFESTAT20262720260901.csv SCUANAGRAFESTAT20252620250901.csv') == "SCUANAGRAFESTAT20262720260901.csv"
    finally:
        upd.SITE, upd.ROOT = real_site, real_root


def shoreline_history_cases() -> None:
    """Dinamica del litorale 2000–2006 / 2006–2020 dai tratti del Portale Coste ISPRA."""
    import copy
    import shoreline_history as sh

    root = Path(__file__).resolve().parents[1]
    snap = json.loads((root / sh.SNAPSHOT).read_text(encoding="utf-8"))
    probes = {y: json.loads((root / sh.PROBE.format(year=y)).read_text(encoding="utf-8")) for y in (2006, 2020)}
    baseline = json.loads((root / sh.BASELINE).read_text(encoding="utf-8"))
    rebuilt = sh.build_snapshot(probes, baseline, snap["createdAt"])
    assert json.loads(json.dumps(rebuilt, ensure_ascii=False)) == snap, "lo snapshot non si ricostruisce identico dalle sonde"
    km = sh.verified(snap)
    # km 2000–2006 letti dal riepilogo della sonda (lunghezze ricalcolate in UTM 32N, non Shape__Length, che ISPRA misura nella proiezione d'origine): scarto di scala ≈ 0,2%, tolleranza 0,3% + 2 m
    for code, erosion, stable, advance in (("046005", 0.204, 0.942, 1.737), ("046013", 0.847, 1.808, 2.289),
                                           ("046024", 0.0, 0.861, 3.210), ("046033", 0.609, 1.449, 5.869)):
        got = km["2000–2006"][code]
        assert all(abs(a - b) <= 0.003 * b + 0.002 for a, b in ((got["erosion"], erosion), (got["stable"], stable), (got["advance"], advance))), (code, got)
    # 2006–2020 = km pubblicati (costa-mare-v123)
    assert abs(km["2006–2020"]["046033"]["erosion"] - 0.117421940399078) < 1e-6
    series = sh.component_series(snap)
    assert series["046024"]["Erosione"]["values"][0] == 0.0
    assert abs(series["046013"]["Erosione"]["values"][0] - 17.12) < 0.01 and abs(series["046013"]["Erosione"]["values"][1] - 7.93) < 0.01

    def metric(period: str = "2006–2020", shift: float = 0.0) -> dict:
        rows = [{"town": "Massarosa", "code": "046018", "notApplicable": True, "parts": []}]
        for code, town in (("046005", "Camaiore"), ("046013", "Forte dei Marmi"), ("046024", "Pietrasanta"), ("046033", "Viareggio")):
            late = sh.shares(km["2006–2020"][code])
            rows.append({"town": town, "code": code, "parts": [{"key": k, "value": late[k] + (shift if k == "erosion" else 0)} for k in sh.LABELS]})
        return {sh.METRIC: {"meta": {"year": period}, "method": {}, "rows": rows}, sh.PROTECTED: {"meta": {}, "method": {}, "rows": []}}

    m = metric()
    sh.apply(m, snap, sh.SNAPSHOT)
    rows = m[sh.METRIC]["rows"]
    assert "componentSeries" not in rows[0] and all(set(r["componentSeries"]) == {"Erosione", "Stabile", "Avanzamento"} for r in rows[1:])
    assert m[sh.METRIC]["meta"]["historyPeriodLabels"] == {"2006": "2000–2006", "2020": "2006–2020"}
    assert "non disponibile alla fonte" in m[sh.PROTECTED]["method"]["historyNote"]
    assert "±25 m" in m[sh.METRIC]["historyPresentation"]["note"] and "Portale Coste" in m[sh.METRIC]["meta"]["historySource"]
    for bad in (metric("2020"), metric(shift=0.01)):
        try:
            sh.apply(bad, snap, sh.SNAPSHOT)
            raise AssertionError("dinamica del litorale: periodo o valore pubblicato diverso accettato")
        except sh.ShorelineHistoryError:
            pass
    tampered = copy.deepcopy(snap)
    tampered["layers"]["2006"]["records"][0][5] += 1
    broken_baseline = copy.deepcopy(baseline)
    broken_baseline["shorelineDynamics2006_2020"]["towns"]["046013"]["stableKm"] += 0.001
    broken_probe = copy.deepcopy(probes)
    broken_probe[2006]["result"]["features"][0]["attributes"]["Shape__Length"] += 1
    for action in (lambda: sh.verified(tampered), lambda: sh.build_snapshot(probes, broken_baseline, "x"),
                   lambda: sh.build_snapshot(broken_probe, baseline, "x")):
        try:
            action()
            raise AssertionError("dinamica del litorale: righe, sonda o km pubblicati alterati accettati")
        except sh.ShorelineHistoryError:
            pass


def pab_history_cases() -> None:
    """PAB 2025: righe congelate dall'A-1 riconciliate al totale stampato, righe lette a vista, serie 2025–2026."""
    import copy
    import pab_history as ph
    snap = json.loads((Path(__file__).resolve().parents[1] / ph.SNAPSHOT).read_text(encoding="utf-8"))
    assert snap["qualityGate"]["status"] == "PASS" and snap["years"] == [2025, 2026]
    assert snap["source"]["sha256"] == "7828c9afac113dbbe4e7279879ba44fc8ceeac928b81b76a74aa0767a0ba906f"
    assert snap["totals"] == {"rows": 6221, "uniqueCodes": 4544, "programmedCents": 1535504956,
                              "unscheduledCents": 34600000, "allegatoBA1Cents": 1570104956}
    # Pagina 12 dell'Allegato A-1 letta a vista: codice, Comune, importo.
    rows = {(r[0], r[3]): r for r in snap["records"]}
    for code, town, cents in (("2025CB1E4081", "Massarosa", 172419), ("2025CB1E4082", "Massarosa", 154401),
                              ("2025CB1E4083", "Massarosa", 496833), ("2025CB1E3644", "Camaiore", 177185)):
        r = rows[(code, cents)]
        assert r[1] == town and r[2] == "Lucca" and r[4] == 12, r
    towns = ph.by_town(snap)
    assert towns["massarosa"] == {"rows": 482, "amountEur": 1621608.94}
    assert towns["forte dei marmi"] == {"rows": 27, "amountEur": 97822.44}
    assert sum(t["rows"] for k, t in towns.items()) + sum(1 for r in snap["records"] if r[1] == "NULL") == 6221

    def metrics(year: str = "2026") -> dict:
        out = {}
        for key, values in (("pabProgrammedInterventions", (464, 27)), ("pabProgrammedMaintenanceValue", (1998372.37, 98194.06))):
            out[key] = {"meta": {"year": year}, "method": {}, "rows": [
                {"town": "Massarosa", "value": values[0]}, {"town": "Forte dei Marmi", "value": values[1]}]}
        out[ph.LENGTH] = {"meta": {"year": year}, "method": {}, "rows": []}
        return out

    m = metrics()
    ph.apply(m, snap, ph.SNAPSHOT)
    assert m["pabProgrammedInterventions"]["rows"][0]["series"] == {"years": [2025, 2026], "values": [482, 464]}
    assert m["pabProgrammedMaintenanceValue"]["rows"][1]["series"] == {"years": [2025, 2026], "values": [97822.44, 98194.06]}
    assert "oscurato" in m["pabProgrammedInterventions"]["method"]["historyNote"]
    assert "non disponibile alla fonte" in m[ph.LENGTH]["method"]["historyNote"] and "series" not in str(m[ph.LENGTH]["rows"])
    for key in ph.METRICS:
        assert m[key]["meta"]["historySource"].endswith("PAB 2025 e 2026, Allegato A-1")
    assert "codice proprio" in m["pabProgrammedInterventions"]["historyPresentation"]["note"]
    assert "non spesa sostenuta" in m["pabProgrammedMaintenanceValue"]["historyPresentation"]["note"]
    assert "historySource" not in m[ph.LENGTH]["meta"] and "historyPresentation" not in m[ph.LENGTH]
    broken = copy.deepcopy(snap)
    broken["records"][0][3] += 1
    for bad, why in ((broken, "riga modificata"), ({**snap, "referenceYear": 2024}, "anno diverso")):
        try:
            ph.apply(metrics(), bad, ph.SNAPSHOT)
        except ph.PabHistoryError:
            pass
        else:
            raise AssertionError(why)
    for bad_metrics, why in ((metrics("2025"), "anno pubblicato"),):
        try:
            ph.apply(bad_metrics, snap, ph.SNAPSHOT)
        except ph.PabHistoryError:
            pass
        else:
            raise AssertionError(why)
    unknown = metrics()
    unknown["pabProgrammedInterventions"]["rows"].append({"town": "Firenze", "value": 1})
    try:
        ph.apply(unknown, snap, ph.SNAPSHOT)
    except ph.PabHistoryError:
        pass
    else:
        raise AssertionError("Comune assente dal PAB 2025")


def lotto11_territory_cases() -> None:
    """Lotto 11: confronti Toscana (reticolo, grafo, aree protette, RTCave, UCS, SISBON) e storico DEGURBA."""
    import copy
    import io
    import territory_benchmark as tb
    import remediation_benchmark as rb
    import degurba_history as dh
    from openpyxl import Workbook

    root = Path(__file__).resolve().parents[1]
    snap = json.loads((root / tb.BENCHMARK).read_text(encoding="utf-8"))
    assert snap["qualityGate"]["status"] == "PASS" and snap["sources"]["changedSinceMunicipalSnapshot"] == []
    t = snap["tuscany"]
    # densità = km / superficie regionale; quote = ettari / superficie
    area = snap["region"]["areaKm2"]
    assert 22_900 < area < 23_100
    assert abs(t["reticulum"]["fullNetworkDensity"] - t["reticulum"]["fullNetworkKm"] / area) < 1e-9
    assert abs(t["roads"]["graphDensity"] - t["roads"]["graphKm"] / area) < 1e-9
    assert abs(t["protected"]["totalSharePct"] - t["protected"]["totalUnionHa"] / (area * 100) * 100) < 1e-9
    assert t["protected"]["totalUnionHa"] >= max(t["protected"]["categoriesHa"].values()) - 1e-6, "unione minore di una categoria"
    # RTCave: conteggi indipendenti dal file grezzo congelato (stessi valori originali del JSON)
    import base64, gzip
    raw = json.loads(gzip.decompress(base64.b64decode((root / t["rtcave"]["rawSnapshot"]).read_bytes())))["data"]
    assert t["rtcave"]["records"] == len(raw) == t["rtcave"]["counts"]["total"]
    assert t["rtcave"]["counts"]["state_active"] == sum(1 for r in raw if r.get("stato") == "Attiva")
    assert t["rtcave"]["counts"]["prod_ornamental"] == sum(1 for r in raw if r.get("tipo_produzione") == "ORNAMENTALE")
    # UCS: le macroclassi coprono il totale, la regola dei Comuni sugli attributi riproduce i valori pubblicati (cancello del bot)
    lc = t["landCover"]
    for year, row in lc["sharesPct"].items():
        macro = sum(row[k] for k in ("artificialized", "agricultural", "forest_seminatural_total", "wetlands", "water"))
        assert abs(macro - 100) < 0.01, (year, macro)
    try:
        import pandas as pd
    except ImportError:  # i test offline del bot girano senza pandas: la regola UCS si prova dove c'è
        pd = None
    if pd is not None:
      frame = pd.DataFrame({"codistat": ["046018"] * 3, "area": [10_000.0, 20_000.0, 30_000.0],
                          **{f"c1_{y}": ["1", "2", "3"] for y in ("07", "10", "13", "16", "19")},
                          **{f"c2_{y}": ["14", "21", "31"] for y in ("07", "10", "13", "16", "19")},
                          **{f"c3_{y}": ["141", "211", "311"] for y in ("07", "10", "13", "16", "19")}})
      h = tb.ucs_hectares(frame, "area")
      assert h["totalHa"] == 6 and h["rows"]["2019"]["artificialized"] == 1 and h["rows"]["2019"]["urban_green_cartographic"] == 1 and h["rows"]["2019"]["forest"] == 3
    # gate dei sette Comuni: uno scarto oltre la tolleranza viene segnalato
    errs = tb.check_towns("Prova", {"A": {"km": 1.004}}, {"A": {"km": 1.0}}, {"km": tb.KM_TOL})
    assert errs and not tb.check_towns("Prova", {"A": {"km": 1.002}}, {"A": {"km": 1.0}}, {"km": tb.KM_TOL})
    # apply: densità e quote per lettura; RTCave non applicato con fotografie diverse
    metric = {"meta": {"year": "2022"}, "aggregate": {"parts": [{"key": "length", "label": "L", "value": 2029.655081, "unit": "km"},
                                                               {"key": "density", "label": "D", "value": 5.689283, "unit": "km_per_km2"}]}}
    tb.apply_benchmark("roadNetworkProfile", metric, snap, tb.BENCHMARK)
    b = metric["meta"]["benchmark"]
    assert b["italy"] is None and b["byPart"]["length"]["tuscany"] == b["byPart"]["density"]["tuscany"] == t["roads"]["graphDensity"]
    sites = {"meta": {"year": "5 novembre 2026"}, "aggregate": {"parts": [{"key": "total", "label": "Siti", "value": 90}]}}
    other = copy.deepcopy(snap); other["tuscany"]["rtcave"]["versiliaMatchesPublished"] = False; other["tuscany"]["rtcave"]["sha256"] = "0" * 64
    tb.apply_benchmark("extractiveSites", sites, other, tb.BENCHMARK)
    assert "benchmark" not in sites["meta"], "RTCave applicato con fotografie diverse"

    # PRC: quote toscane = ettari dell'unione per categoria / superficie dei 273 Comuni toscani; la somma delle categorie
    # coincide con l'area totale delle geometrie (sonda: 12.816,96 ha), perché G, GP e ACC non si sovrappongono.
    prc = json.loads((root / tb.PRC_BENCHMARK).read_text(encoding="utf-8"))
    assert prc["qualityGate"]["status"] == "PASS" and prc["region"]["municipalities"] == 273 and prc["region"]["excluded"] == ["036016"]
    assert prc["tuscany"]["counts"] == {"g": 229, "gp": 205, "acc": 45}
    assert abs(sum(prc["tuscany"]["hectares"].values()) - 12816.96) < 1.0
    for k, ha in prc["tuscany"]["hectares"].items():
        assert abs(prc["tuscany"]["sharePct"][k] - ha / prc["region"]["areaHa"] * 100) < 1e-12
    plan = {"meta": {"year": "PRC vigente · variante 2026"}, "aggregate": {"parts": [
        {"key": f"{c}_pct", "label": c, "value": v, "unit": "%"} for c, v in (("g", 0.16), ("gp", 0.032), ("acc", 1.559))]}}
    tb.apply_benchmark("extractivePlanning", plan, snap, tb.BENCHMARK)
    pb = plan["meta"]["benchmark"]
    assert pb["sourceSnapshot"] == tb.PRC_BENCHMARK and pb["byPart"]["g_ha"] is pb["byPart"]["g_pct"] and pb["byPart"]["acc_pct"]["versilia"] == 1.559

    # SISBON: stessa regola dei Comuni sull'elenco regionale. Conteggi indipendenti per stato (trascritti dal CSV del
    # 8/12/2026): attivi 10+40+50+60+70+120+135+140 = 968+513+200+169+106+292+37+50 = 2.335, più 20, 30 e 90 = 6+36+2 = 44
    # → 2.379; chiusi 200+210+220+230+280 = 2.298+340+98+276+608 = 3.620, più 250 e 260 (uno ciascuno) = 3.622; 300 = 16.
    rsnap = json.loads((root / rb.BENCHMARK).read_text(encoding="utf-8"))
    reg = rb.regional(rb.raw_csv())
    assert (reg["active"], reg["closed"], reg["superseded"], reg["records"]) == (2379, 3622, 16, 6017) == (rsnap["tuscany"]["active"], rsnap["tuscany"]["closed"], rsnap["tuscany"]["superseded"], rsnap["tuscany"]["records"])
    assert rsnap["tuscany"]["residents"] == 3659222 and (rsnap["versilia"]["active"], rsnap["versilia"]["closed"], rsnap["versilia"]["residents"]) == (58, 97, 158520)
    bad = rb.raw_csv().decode("utf-8-sig").replace("10-Notifica attivazione", "999-Stato nuovo", 1).encode()
    try:
        rb.regional(bad)
        raise AssertionError("stato SISBON non classificato accettato")
    except rb.RemediationError:
        pass
    rem = {"meta": {}, "aggregate": {"parts": [{"key": "active", "value": 57}, {"key": "closed", "value": 97}]}}
    try:
        rb.apply_benchmark("remediationProceedings", rem, rsnap, rb.BENCHMARK)
        raise AssertionError("aggregato SISBON diverso accettato")
    except rb.RemediationError:
        pass

    # DEGURBA: file LAU sintetici con la stessa struttura; il 2021 diverso dalla classificazione pubblicata è rifiutato
    def lau(rows, coastal):
        wb = Workbook(); ws = wb.active; ws.title = "IT"
        ws.append(["NUTS3", "LAU CODE", "LAU NAME", "DEGURBA", "COASTAL AREA"])
        for code, deg in rows.items():
            ws.append(["ITI12", code, "x", deg, coastal(code)])
        buf = io.BytesIO(); wb.save(buf); return buf.getvalue()
    deg = {c: (3 if c == "046030" else 2) for c in dh.CODES}
    published = {c: {"degurba": deg[c], "coastalZone": c != "046030"} for c in dh.CODES}
    raws = {2011: lau(deg, lambda c: "no" if c == "046030" else "yes"), 2021: lau(deg, lambda c: 0 if c == "046030" else 1)}
    built = dh.build(raws, published)
    assert built["towns"]["046033"]["degurba"] == [2, 2] and built["towns"]["046030"]["coastal"] == [False, False]
    wrong = dict(deg); wrong["046033"] = 1
    try:
        dh.build({2011: raws[2011], 2021: lau(wrong, lambda c: 1)}, published)
        raise AssertionError("DEGURBA 2021 diverso dalla classificazione pubblicata accettato")
    except dh.DegurbaError:
        pass
    print("Lotto 11: confronti Toscana ricalcolati (densità, quote, RTCave dal grezzo, UCS 100%, SISBON 2.379/3.622/16), fotografie RTCave diverse rifiutate, DEGURBA 2021 verificato")


def lotto13_agri_cases() -> None:
    """Lotto 13: confronto Toscana/Italia dei profili agricoli 2020, ricomposto solo da file del repository."""
    import copy
    import agri_census_benchmark as ab

    root = Path(__file__).resolve().parents[1]
    snap = json.loads((root / ab.BENCHMARK.format(year="2020")).read_text(encoding="utf-8"))
    assert ab.compose() == snap, "snapshot del confronto agricolo diverso dalla ricomposizione"
    assert snap["qualityGate"]["status"] == "PASS"
    parts = snap["parts"]
    # stessi conteggi ITE1/IT della regola verificata sui sette Comuni
    assert (parts["youngManagers"]["tuscany"]["numerator"], parts["youngManagers"]["tuscany"]["denominator"]) == (4389, 52300)
    assert (parts["youngManagers"]["italy"]["numerator"], parts["youngManagers"]["italy"]["denominator"]) == (104885, 1130513)
    # attività connesse: denominatore = aziende per centro aziendale (stessa fonte del confronto del numero di aziende)
    assert parts["connectedActivities"]["tuscany"]["denominator"] == 52337
    assert parts["connectedActivities"]["italy"]["denominator"] == 1133006
    for p in parts.values():
        for area in ("tuscany", "italy"):
            assert abs(p[area]["value"] - p[area]["numerator"] / p[area]["denominator"] * 100) < 1e-9
    crops = snap["crops"]
    assert abs(crops["ARLAND"]["tuscany"]["sauHa"] - 667001.03) < 1e-6 and abs(crops["ARLAND"]["italy"]["sauHa"] - 12431785.2) < 1e-6
    assert crops["OLIVTTR"]["versilia"]["coverage"] == "4/7" and crops["VINEY"]["versilia"]["coverage"] == "6/7"
    # una regola non univoca blocca il confronto
    bad = json.loads(ab.RULES.read_text(encoding="utf-8"))
    bad["parts"]["innovation"]["status"] = "FAIL"
    original = ab._read
    ab._read = lambda path: bad if path == ab.RULES else original(path)
    try:
        ab.compose()
        raise AssertionError("regola FAIL accettata")
    except ab.AgriBenchmarkError:
        pass
    finally:
        ab._read = original
    # materializzazione: una voce per lettura, nell'ordine della scheda; Italia presente
    metric = {"meta": {"year": "2020"}, "aggregate": {"parts": [
        {"key": "youngManagers", "label": "Capi azienda fino a 40 anni", "value": 7.21, "numerator": 69, "denominator": 957,
         "aggregation": "Rapporto tra somme."},
        {"key": "femaleHolders", "label": "Aziende con conduttrice donna", "value": 35.38, "numerator": 334, "denominator": 944,
         "aggregation": "Rapporto tra somme."}]}}
    ab.apply_benchmark("agriculturalRenewalAndLeadership", metric, snap, "x.json")
    b = metric["meta"]["benchmark"]
    assert b["defaultPart"] == "part-0" and b["byPart"]["part-1"]["townPart"] == "femaleHolders"
    assert b["italy"] == parts["youngManagers"]["italy"]["value"] and b["byPart"]["part-1"]["italy"] == parts["femaleHolders"]["italy"]["value"]
    crop = {"meta": {"year": "2020"}, "aggregate": {"parts": [{"key": k, "label": k} for k in ab.CROPS]}}
    ab.apply_benchmark("cropProfile", copy.deepcopy(crop), snap, "x.json")
    ab.apply_benchmark("cropProfile", crop, snap, "x.json")
    e = crop["meta"]["benchmark"]["byPart"]
    assert e["part-0"]["unit"] == "percent" and "townPart" not in e["part-0"] and "4/7" in e["part-2"]["versiliaNote"]

def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        ars_cases(Path(tmp))
        mobility_cases(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        asia_cases(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        agcom_cases(Path(tmp))
    mef_probe_cases()
    sdmx_probe_cases()
    bdi_branches_probe_cases()
    with tempfile.TemporaryDirectory() as tmp:
        tourism_cases(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        soil_cases(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        aci_cases(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        omi_cases(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        mim_cases(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        gaia_cases(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        erp_cases(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        bdi_branches_cases(Path(tmp))
    with tempfile.TemporaryDirectory() as tmp:
        opencivitas_needs_cases(Path(tmp))
    aci_vehicles_history_cases()
    mef_taxpayers_history_cases()
    irpef_history_cases()
    openbdap_refresh_cases()
    lotto1_history_cases()
    rgs_staff_history_cases()
    ftth_history_cases()
    fuel_benchmark_cases()
    pun_ev_points_cases()
    tpl_gtfs_cases()
    fiscal_recovery_history_cases()
    openbdap_debt_cases()
    omi_history_cases()
    income_distribution_history_cases()
    income_distribution_benchmark_cases()
    mim_students_history_cases()
    asia_micro_units_history_cases()
    siope_cash_benchmarks_cases()
    irpef_benchmarks_cases()
    infancy_history_cases()
    lotto5_history_cases()
    social_spending_history_cases()
    lotto6_environment_cases()
    agri2010_cases()
    agri2010_territory_cases()
    pab_history_cases()
    shoreline_history_cases()
    lotto11_territory_cases()
    bathing_quality_cases()
    climate_reference_cases()
    pharmacy_history_cases()
    imu_benchmark_cases()
    lotto13_agri_cases()
    with tempfile.TemporaryDirectory() as tmp:
        istat_famiglie_cases(Path(tmp))
    openbdap_benchmarks_cases()
    source_probe_cases(Path("."))
    print("Aggiornatori dalla fonte: ARS stesso export invariato, revisione e Toscana rilevate, periodo nuovo rifiutato; mobilità P2 ricostruita 7/7 identica, rigiro senza modifiche; ASIA-UL ricostruita 7/7 identica, anno nuovo accettato, Comune incompleto rifiutato; AGCOM FTTH ricostruita 7/7 identica, edizione nuova accettata, edizione vecchia e Comune mancante rifiutati; sonda MEF limitata agli atti DIMUNIC; capacità ricettiva pubblicata ricostruita identica, anno nuovo accettato con perimetro dichiarato, anno precedente rifiutato; consumo di suolo anno nuovo accettato con benchmark ufficiali, anno precedente rifiutato; parco ACI ricostruito 7/7 identico da un anno nuovo, anno pubblicato rifiutato; OMI al punto medio con semestre pubblicato rigiocato, replay diverso e semestre vecchio rifiutati; sonda generica dei fogli; morosità ERP esercizio nuovo riconciliato e prospetti incoerenti rifiutati; acqua GAIA 70 località ricostruite identiche, semestre nuovo accettato, periodo vecchio, parametro cambiato e semestre precedente rifiutati; sedi scolastiche MIM ricostruite 7/7 identiche, a.s. nuovo accettato, a.s. precedente, Comune mancante e altro anno rifiutati; sportelli Banca d'Italia: serie 2018–2025 ricostruita con chiave banca + sede, riconciliazione Istat 2022 obbligatoria, anno aperto rifiutato; fabbisogni standard OpenCivitas 2023 riconciliati con la sonda, aggregati sui Comuni valutabili, valori diversi e annualità assente rifiutati; serie dei componenti per famiglia con aggregati componenti/famiglie e riscontro toscano; serie ACI del parco autovetture con ultimo anno vincolato al pubblicato; serie dei contribuenti con POSAS a due anni e ultimo anno vincolato; serie MIM con anagrafe di ciascun anno e ultimo anno vincolato; serie ASIA-UL delle micro unità con totali vincolati alle unità locali; confronto Toscana della cassa SIOPE con 7/7 e soglia del 90%; confronto Toscana/Italia dell'addizionale IRPEF pesato per residenti, esenzioni per categoria escluse, 7/7 e 90% PASS")


if __name__ == "__main__":
    main()
