#!/usr/bin/env python3
"""Trasporto pubblico programmato (GTFS regionali Autolinee Toscane e Trenitalia) per Comune: sette Comuni e Toscana.

Stesse regole dello snapshot `mobilita-tpl-2026-08-26.json`:
- giornata di servizio: service_id attivi da calendar.txt e calendar_dates.txt nella data di riferimento;
- territorio: coordinate GTFS della fermata nei confini Istat 2026 (poligoni comunali, UTM 32N), non il nome;
- corsa: una trip_id attiva è contata una volta per Comune se ferma in almeno uno stop del Comune con salita o discesa
  consentita;
- punto di accesso: coppia (feed, stop_id) servita nella giornata da almeno una corsa attiva con salita o discesa;
- ampiezza del servizio: differenza in ore, sui secondi GTFS, tra la prima e l'ultima partenza programmata (salita
  consentita) nel Comune; orari oltre 24:00 nella stessa giornata operativa.
Confronto Toscana (stesso giorno, stessi file, tutti i 273 Comuni, gli stessi due aggregati di Versilia):
- scala assoluta: media dei conteggi comunali sui 273 Comuni (0 per un Comune senza servizio nella giornata), come la
  «Media dei 7 Comuni»; per l'ampiezza oraria la media è sui Comuni con servizio, dichiarati;
- scala per 1.000 residenti: somma dei conteggi comunali / residenti toscani al 1° gennaio 2026 × 1.000, come la
  «Media ponderata dei 7 Comuni».
Il GTFS è regionale: un confronto Italia con le stesse regole non esiste.
"""
from __future__ import annotations

import csv
import hashlib
import io
import math
import struct
import zipfile
from datetime import date, timedelta
from typing import Any, Callable, Iterable

BUS_URL = "https://regionetoscana.smartregion.toscana.it/mobility/artifacts/gtfs"
RAIL_URL = ("https://dati.toscana.it/dataset/8bb8f8fe-fe7d-41d0-90dc-49f2456180d1/"
            "resource/4f85393b-357d-443d-8378-65de4198505f/download/trenitalia.gtfs")
BOUNDARIES_URL = "https://www.istat.it/storage/cartografia/confini_amministrativi/generalizzati/2026/Limiti01012026_g.zip"
SNAPSHOT = "data/source-snapshots/mobilita-tpl-{date}.json"
KEYS = ("scheduledTplTripsPer1000", "activeTplAccessPoints", "tplServiceSpan")
TOWNS = {"046005": "Camaiore", "046013": "Forte dei Marmi", "046018": "Massarosa", "046024": "Pietrasanta",
         "046028": "Seravezza", "046030": "Stazzema", "046033": "Viareggio"}
TUSCANY_REGION = 9


class GtfsError(RuntimeError):
    pass


# ------------------------------------------------------------------ geometria: proiezione UTM 32N (WGS84) e poligoni

def utm32(lat: float, lon: float) -> tuple[float, float]:
    """Latitudine/longitudine WGS84 → coordinate UTM fuso 32 nord (EPSG:32632), formule di Snyder."""
    a, f, k0 = 6378137.0, 1 / 298.257223563, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    phi, lam, lam0 = math.radians(lat), math.radians(lon), math.radians(9.0)
    n = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    t, c = math.tan(phi) ** 2, ep2 * math.cos(phi) ** 2
    aa = math.cos(phi) * (lam - lam0)
    m = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * phi - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * phi)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * phi) - (35 * e2 ** 3 / 3072) * math.sin(6 * phi))
    x = k0 * n * (aa + (1 - t + c) * aa ** 3 / 6 + (5 - 18 * t + t * t + 72 * c - 58 * ep2) * aa ** 5 / 120) + 500000.0
    y = k0 * (m + n * math.tan(phi) * (aa * aa / 2 + (5 - t + 9 * c + 4 * c * c) * aa ** 4 / 24 + (61 - 58 * t + t * t + 600 * c - 330 * ep2) * aa ** 6 / 720))
    return x, y


def read_shapefile(shp: bytes, dbf: bytes) -> list[tuple[dict[str, Any], list[list[tuple[float, float]]], tuple[float, float, float, float]]]:
    """Poligoni (tipo 5) con attributi DBF: [(attributi, anelli, bbox)]."""
    # DBF
    nrec, hlen, rlen = struct.unpack("<IHH", dbf[4:12])
    fields, pos = [], 32
    while dbf[pos] != 0x0D:
        name = dbf[pos:pos + 11].split(b"\0", 1)[0].decode("latin1")
        fields.append((name, chr(dbf[pos + 11]), dbf[pos + 16]))
        pos += 32
    records = []
    for i in range(nrec):
        raw = dbf[hlen + i * rlen: hlen + (i + 1) * rlen]
        off, rec = 1, {}
        for name, typ, size in fields:
            val = raw[off:off + size].decode("latin1").strip()
            rec[name] = (int(val) if val.lstrip("-").isdigit() else val) if typ == "N" else val
            off += size
        records.append(rec)
    # SHP
    out, pos, i = [], 100, 0
    while pos < len(shp):
        _, length = struct.unpack(">ii", shp[pos:pos + 8])
        body = shp[pos + 8: pos + 8 + length * 2]
        pos += 8 + length * 2
        stype = struct.unpack("<i", body[:4])[0]
        if stype == 0:
            out.append((records[i], [], (0, 0, 0, 0))); i += 1
            continue
        if stype not in (5, 15, 25):
            raise GtfsError(f"tipo di geometria non atteso {stype}")
        bbox = struct.unpack("<4d", body[4:36])
        nparts, npoints = struct.unpack("<ii", body[36:44])
        parts = list(struct.unpack(f"<{nparts}i", body[44:44 + 4 * nparts])) + [npoints]
        base = 44 + 4 * nparts
        pts = [struct.unpack("<2d", body[base + 16 * k: base + 16 * k + 16]) for k in range(npoints)]
        out.append((records[i], [pts[parts[k]:parts[k + 1]] for k in range(nparts)], bbox))
        i += 1
    return out


def inside(x: float, y: float, rings: list[list[tuple[float, float]]]) -> bool:
    """Regola pari-dispari su tutti gli anelli (i buchi si sottraggono da soli)."""
    hit = False
    for ring in rings:
        j = len(ring) - 1
        for k in range(len(ring)):
            xi, yi = ring[k]
            xj, yj = ring[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                hit = not hit
            j = k
    return hit


def municipalities(boundaries_zip: bytes) -> list[tuple[str, list, tuple]]:
    with zipfile.ZipFile(io.BytesIO(boundaries_zip)) as z:
        names = z.namelist()
        shp = next(n for n in names if n.lower().endswith(".shp") and "/com" in n.lower().replace("\\", "/"))
        dbf = shp[:-4] + ".dbf"
        polys = read_shapefile(z.read(shp), z.read(dbf))
    out = []
    for rec, rings, bbox in polys:
        if int(rec.get("COD_REG", 0)) == TUSCANY_REGION:
            out.append((str(rec["PRO_COM_T"]), rings, bbox))
    if len(out) != 273:
        raise GtfsError(f"Comuni toscani nei confini Istat: {len(out)}")
    return out


def locate(lat: float, lon: float, polys: list) -> str | None:
    x, y = utm32(lat, lon)
    for code, rings, (x0, y0, x1, y1) in polys:
        if x0 <= x <= x1 and y0 <= y <= y1 and inside(x, y, rings):
            return code
    return None


# ------------------------------------------------------------------ GTFS

def _rows(z: zipfile.ZipFile, name: str) -> Iterable[dict[str, str]]:
    member = next((n for n in z.namelist() if n.split("/")[-1] == name), None)
    if member is None:
        return iter(())
    with z.open(member) as fh:
        yield from csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig", newline=""))


def secs(value: str) -> int:
    h, m, s = (int(x) for x in value.strip().split(":"))
    return h * 3600 + m * 60 + s


def active_services(z: zipfile.ZipFile, day: date) -> tuple[set[str], tuple[str, str]]:
    ymd, wd = day.strftime("%Y%m%d"), ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")[day.weekday()]
    active, starts, ends = set(), [], []
    for r in _rows(z, "calendar.txt"):
        starts.append(r["start_date"]); ends.append(r["end_date"])
        if r["start_date"] <= ymd <= r["end_date"] and r.get(wd, "0").strip() == "1":
            active.add(r["service_id"])
    for r in _rows(z, "calendar_dates.txt"):
        starts.append(r["date"]); ends.append(r["date"])
        if r["date"] == ymd:
            (active.add if r["exception_type"].strip() == "1" else active.discard)(r["service_id"])
    window = (min(starts), max(ends)) if starts else ("", "")
    return active, window


def feed_summary(raw: bytes, label: str, day: date, polys: list) -> dict[str, Any]:
    """Per Comune toscano: corse (set), punti di accesso (set di stop_id), partenze minima e massima (secondi)."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        services, window = active_services(z, day)
        trip_route = {r["trip_id"]: (r.get("route_id") or "") for r in _rows(z, "trips.txt") if r["service_id"] in services}
        trips = set(trip_route)
        stop_town = {}
        for r in _rows(z, "stops.txt"):
            if r.get("location_type", "").strip() not in ("", "0"):
                continue
            try:
                lat, lon = float(r["stop_lat"]), float(r["stop_lon"])
            except (KeyError, ValueError):
                continue
            town = locate(lat, lon, polys)
            if town:
                stop_town[r["stop_id"]] = town
        towns: dict[str, dict[str, Any]] = {}
        for r in _rows(z, "stop_times.txt"):
            if r["trip_id"] not in trips:
                continue
            town = stop_town.get(r["stop_id"])
            if town is None:
                continue
            pickup = r.get("pickup_type", "").strip() in ("", "0", "2", "3")
            drop = r.get("drop_off_type", "").strip() in ("", "0", "2", "3")
            if not (pickup or drop):
                continue
            t = towns.setdefault(town, {"trips": set(), "stops": set(), "routes": set(), "first": None, "last": None})
            t["trips"].add(r["trip_id"]); t["stops"].add(r["stop_id"]); t["routes"].add(trip_route[r["trip_id"]])
            dep = (r.get("departure_time") or r.get("arrival_time") or "").strip()
            if pickup and dep:
                s = secs(dep)
                t["first"] = s if t["first"] is None else min(t["first"], s)
                t["last"] = s if t["last"] is None else max(t["last"], s)
    return {"label": label, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "serviceWindow": [window[0], window[1]],
            "activeServiceIds": len(services), "activeTrips": len(trips), "towns": towns}


def combine(feeds: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for f in feeds:
        for town, t in f["towns"].items():
            o = out.setdefault(town, {"trips": 0, "byFeed": {}, "accessPoints": 0, "routes": 0, "first": None, "last": None})
            o["trips"] += len(t["trips"]); o["byFeed"][f["label"]] = len(t["trips"]); o["routes"] += len(t["routes"])
            o["accessPoints"] += len(t["stops"])  # coppie (feed, stop_id): i feed non condividono gli identificativi
            for k, fn in (("first", min), ("last", max)):
                if t[k] is not None:
                    o[k] = t[k] if o[k] is None else fn(o[k], t[k])
    for o in out.values():
        o["spanHours"] = round((o["last"] - o["first"]) / 3600, 2) if o["first"] is not None and o["last"] is not None else None
    return out


def hhmmss(seconds: int) -> str:
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def display(seconds: int) -> str:
    h = seconds // 3600
    return f"{h % 24:02d}:{seconds % 3600 // 60:02d}" + (" (+1 giorno)" if h >= 24 else "")


def build_snapshot(fetch: Callable[[str], bytes], day: date, day_label: str, population: dict[str, int], tus_population: int,
                   previous: dict[str, Any] | None = None) -> dict[str, Any]:
    """`population`: codice Istat → residenti al 1° gennaio 2026 dei sette Comuni. `previous`: snapshot precedente,
    per il controllo del metodo sul feed ferroviario quando il file non è cambiato."""
    boundaries = fetch(BOUNDARIES_URL)
    polys = municipalities(boundaries)
    bus, rail = fetch(BUS_URL), fetch(RAIL_URL)
    feeds = [feed_summary(bus, "bus", day, polys), feed_summary(rail, "rail", day, polys)]
    for f in feeds:
        lo, hi = f["serviceWindow"]
        if not (lo <= day.strftime("%Y%m%d") <= hi) or f["activeTrips"] == 0:
            raise GtfsError(f"{f['label']}: {day} fuori dalla finestra di servizio {lo}–{hi}")
    towns = combine(feeds)
    check = None
    if previous:
        old_rail = previous["sources"]["GTFS Trenitalia"]
        if old_rail["sha256"] == feeds[1]["sha256"]:
            # Stesso file ferroviario dello snapshot precedente: le corse ferroviarie di quella data devono tornare uguali.
            old_day = date.fromisoformat(previous["referenceDate"])
            replay = feed_summary(rail, "rail", old_day, polys)["towns"]
            for code, name in TOWNS.items():
                got, want = len(replay.get(code, {}).get("trips", ())), previous["raw"][name]["railTrips"]
                if got != want:
                    raise GtfsError(f"metodo non riprodotto: corse ferroviarie {name} {old_day} {got} ≠ {want}")
            check = f"corse ferroviarie del {old_day} riprodotte 7/7 sullo stesso file Trenitalia"
    raw = {}
    for code, name in TOWNS.items():
        t = towns.get(code)
        if t is None or t["spanHours"] is None:
            raise GtfsError(f"{name}: nessun servizio nella giornata")
        pop = population[code]
        raw[name] = {"trips": t["trips"], "busTrips": t["byFeed"].get("bus", 0), "railTrips": t["byFeed"].get("rail", 0),
                     "activeAccessPoints": t["accessPoints"], "routes": t["routes"], "first": hhmmss(t["first"]), "last": hhmmss(t["last"]),
                     "serviceSpanHours": t["spanHours"], "population": pop, "tripsPer1000": t["trips"] / pop * 1000,
                     "accessPointsPer1000": t["accessPoints"] / pop * 1000, "firstDisplay": display(t["first"]),
                     "lastDisplay": display(t["last"]), "status": "ok"}
    served = {c: t for c, t in towns.items() if t["spanHours"] is not None}
    if not 200 <= len(served) <= 273:
        raise GtfsError(f"Toscana: {len(served)} Comuni con servizio")
    trips, points = sum(t["trips"] for t in towns.values()), sum(t["accessPoints"] for t in towns.values())
    tus = {"municipalities": 273, "served": len(served), "population": tus_population,
           "trips": trips, "tripsMean": trips / 273, "tripsPer1000": trips / tus_population * 1000,
           "accessPoints": points, "accessPointsMean": points / 273, "accessPointsPer1000": points / tus_population * 1000,
           "serviceSpanMean": sum(t["spanHours"] for t in served.values()) / len(served)}
    return {
        "schemaVersion": 1, "snapshotVersion": f"{day.isoformat()}-v1", "status": "release-verified-7of7",
        "referenceDate": day.isoformat(), "referenceDay": day_label,
        "scope": {"coverage": "7/7", "towns": list(TOWNS.values()), "modes": ["autobus", "ferrovia"], "tuscany": "273 Comuni"},
        "sources": {"Istat confini 2026": {"url": BOUNDARIES_URL, "sha256": hashlib.sha256(boundaries).hexdigest(), "bytes": len(boundaries)},
                    "GTFS Autolinee Toscane": {"url": BUS_URL, **{k: feeds[0][k] for k in ("sha256", "bytes", "serviceWindow", "activeServiceIds", "activeTrips")}},
                    "GTFS Trenitalia": {"url": RAIL_URL, **{k: feeds[1][k] for k in ("sha256", "bytes", "serviceWindow", "activeServiceIds", "activeTrips")}}},
        "rules": previous["rules"] if previous else {}, "derivation": {**(previous["derivation"] if previous else {}), "benchmarkTuscany": (
            "Toscana con gli stessi file e lo stesso giorno, 273 Comuni: media dei conteggi comunali (0 se il Comune non ha servizio) "
            "per la scala assoluta, somma dei conteggi comunali / residenti toscani × 1.000 per la scala rapportata; ampiezza oraria "
            "media sui Comuni con servizio.")},
        "raw": raw, "tuscany": tus,
        "tuscanyTowns": {c: {"trips": t["trips"], "accessPoints": t["accessPoints"], "spanHours": t["spanHours"]} for c, t in sorted(towns.items())},
        "methodCheck": check,
        "qualityGate": {"status": "PASS", "note": "7/7 Comuni con servizio; Toscana 273 Comuni attribuiti con i confini Istat 2026."},
    }
