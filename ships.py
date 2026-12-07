#!/usr/bin/env python3
"""Live tanker watch for SupplyMap, from free AIS ship positions.

Two free sources:
  digitraffic (default)  Finland's open AIS feed: Gulf of Finland and Finnish waters,
                         the route to Russia's Baltic oil ports. No sign-up, no key.
  aisstream              Global chokepoints (Hormuz, Suez...). Needs a free key from
                         aisstream.io (sign-ups were paused in December 2026).

  python ships.py                      Baltic snapshot from Digitraffic
  python ships.py --source aisstream   listen to global chokepoints for 10 minutes


Listens to the world's oil chokepoints for a few minutes, then writes:
  ships/latest.json   tankers seen per chokepoint, how many sit deep in the water
                      (likely loaded), and every ship of a tracked company
  ships/history.csv   one row per chokepoint per run, so trends show up fast

Setup: get a free key at aisstream.io, save it in ships/aisstream_key.txt
(or set AISSTREAM_API_KEY), then `pip install websockets`.

  python ships.py              listen 10 minutes, then write
  python ships.py --minutes 3  shorter run

Limits: AIS says where a ship is, how fast it goes, where it says it's heading and
how deep it sits. It does not say whose cargo it carries.
"""
import asyncio
import csv
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "ships"
URL = "wss://stream.aisstream.io/v0/stream"

# Boxes are [[lat, lon], [lat, lon]] corners.
ZONES = {
    "Strait of Hormuz": [[25.0, 55.0], [27.2, 57.8]],
    "Persian Gulf terminals": [[24.0, 48.0], [30.0, 53.5]],
    "Bab el-Mandeb (Red Sea)": [[11.0, 42.0], [14.0, 44.5]],
    "Suez Canal": [[29.8, 32.2], [31.4, 32.7]],
    "Strait of Malacca": [[1.0, 103.0], [2.5, 104.6]],
    "US Gulf Coast": [[26.5, -97.8], [30.3, -93.0]],
}
LOADED_DRAUGHT_M = 13.0   # big crude tankers sit about 9-12 m empty and 15-22 m full


def zone_of(lat, lon):
    for name, ((a, b), (c, d)) in ZONES.items():
        if min(a, c) <= lat <= max(a, c) and min(b, d) <= lon <= max(b, d):
            return name
    return None


def load_fleets():
    """Ship name -> company, from fleet names in the companies' own filings."""
    raw = json.loads((OUT / "fleets.json").read_text())
    return {name: co for co, names in raw.items() for name in names}


def handle(msg, ships, fleets, now=None):
    """Fold one AIS message into the ships table. Pure: easy to test."""
    meta = msg.get("MetaData", {})
    mmsi = meta.get("MMSI")
    if not mmsi:
        return
    s = ships.setdefault(mmsi, {"mmsi": mmsi})
    name = (meta.get("ShipName") or s.get("name") or "").strip().upper()
    if name:
        s["name"] = name
        if name in fleets:
            s["company"] = fleets[name]
    kind = msg.get("MessageType")
    body = msg.get("Message", {}).get(kind, {})
    if kind == "ShipStaticData":
        s["type"] = body.get("Type")
        s["destination"] = (body.get("Destination") or "").strip()
        s["draught"] = body.get("MaximumStaticDraught")
        s["imo"] = body.get("ImoNumber")
    elif kind == "PositionReport":
        lat, lon = body.get("Latitude"), body.get("Longitude")
        if lat is not None and lon is not None:
            s["lat"], s["lon"], s["speed"] = round(lat, 4), round(lon, 4), body.get("Sog")
            s["zone"] = zone_of(lat, lon) or s.get("zone")
    s["seen"] = now or time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())


def is_tanker(s):
    return (s.get("type") is not None and 80 <= s["type"] <= 89) or "company" in s


def summarize(ships, minutes):
    tankers = [s for s in ships.values() if is_tanker(s) and s.get("zone")]
    zones = []
    for z in ZONES:
        here = [s for s in tankers if s["zone"] == z]
        deep = [s for s in here if (s.get("draught") or 0) >= LOADED_DRAUGHT_M]
        moving = [s for s in here if (s.get("speed") or 0) >= 3]
        zones.append({"zone": z, "tankers": len(here), "likely_loaded": len(deep), "moving": len(moving)})
    tracked = sorted((s for s in ships.values() if "company" in s), key=lambda s: (s["company"], s["name"]))
    return {"updated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "listened_minutes": minutes,
            "zones": zones, "tracked_ships": tracked,
            "note": "Counts are ships heard during this run, not a full census. Free AIS lags 1-3 minutes."}


def write(summary):
    OUT.mkdir(exist_ok=True)
    (OUT / "latest.json").write_text(json.dumps(summary, indent=1))
    new = not (OUT / "history.csv").exists()
    with open(OUT / "history.csv", "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time_utc", "zone", "tankers", "likely_loaded", "moving"])
        for z in summary["zones"]:
            w.writerow([summary["updated"], z["zone"], z["tankers"], z["likely_loaded"], z["moving"]])


def api_key():
    k = os.environ.get("AISSTREAM_API_KEY")
    p = OUT / "aisstream_key.txt"
    if not k and p.exists():
        k = p.read_text().strip()
    if not k:
        sys.exit("No key. Get a free one at aisstream.io and save it in ships/aisstream_key.txt")
    return k


async def listen(minutes, connect=None):
    if connect is None:
        import websockets  # pip install websockets
        connect = websockets.connect
    fleets, ships = load_fleets(), {}
    sub = {"APIKey": api_key(), "BoundingBoxes": list(ZONES.values()),
           "FilterMessageTypes": ["PositionReport", "ShipStaticData"]}
    end = time.time() + minutes * 60
    while time.time() < end:
        try:
            async with connect(URL) as ws:
                await ws.send(json.dumps(sub))
                while time.time() < end:
                    raw = await asyncio.wait_for(ws.recv(), timeout=max(1, end - time.time()))
                    handle(json.loads(raw), ships, fleets)
        except asyncio.TimeoutError:
            break
        except Exception as e:  # dropped connection: wait and reconnect
            print(f"  reconnecting: {e}")
            await asyncio.sleep(5)
    return ships


# ---------- Digitraffic (Finland), free and keyless ----------

DT = "https://meri.digitraffic.fi/api/ais/v1/"
RU_OIL_PORTS = {"RUULU": "Ust-Luga", "UST-LUGA": "Ust-Luga", "UST LUGA": "Ust-Luga", "RU ULU": "Ust-Luga",
                "RUPRI": "Primorsk", "PRIMORSK": "Primorsk", "RU PRI": "Primorsk",
                "RULED": "St Petersburg", "RU LED": "St Petersburg", "ST PETERSBURG": "St Petersburg",
                "RUVYS": "Vysotsk", "VYSOTSK": "Vysotsk", "RU VYS": "Vysotsk"}


def port_of(dest):
    d = " ".join((dest or "").upper().replace(">", " ").split())
    for k, v in RU_OIL_PORTS.items():
        if k in d:
            return v
    return None


def digitraffic_snapshot(get, fleets):
    """One pass over Finland's open AIS feed. `get(path)` returns parsed JSON."""
    vessels = {v["mmsi"]: v for v in get("vessels")}
    pos = {f["mmsi"]: f for f in get("locations")["features"]}
    rows = []
    for mmsi, v in vessels.items():
        name = (v.get("name") or "").strip().upper()
        if not (80 <= (v.get("shipType") or 0) <= 89 or name in fleets):
            continue
        p = pos.get(mmsi)
        lon, lat = p["geometry"]["coordinates"] if p else (None, None)
        rows.append({"mmsi": mmsi, "imo": v.get("imo"), "name": name, "company": fleets.get(name),
                     "destination": (v.get("destination") or "").strip(), "russian_port": port_of(v.get("destination")),
                     "draught": round((v.get("draught") or 0) / 10, 1), "lat": lat, "lon": lon,
                     "speed": p["properties"].get("sog") if p else None})
    to_ru = [r for r in rows if r["russian_port"]]
    for_orders = [r for r in rows if "ORDER" in r["destination"].upper()]
    deep = [r for r in rows if r["draught"] >= LOADED_DRAUGHT_M]
    by_port = {}
    for r in to_ru:
        by_port[r["russian_port"]] = by_port.get(r["russian_port"], 0) + 1
    return {"updated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "source": "Digitraffic (Finland), CC BY 4.0",
            "area": "Gulf of Finland and Finnish waters",
            "zones": [{"zone": "Gulf of Finland", "tankers": len(rows), "likely_loaded": len(deep),
                       "moving": len([r for r in rows if (r["speed"] or 0) >= 3])}],
            "heading_to_russian_oil_ports": len(to_ru), "by_russian_port": by_port,
            "no_declared_destination": len(for_orders),
            "tracked_ships": sorted([r for r in rows if r["company"]], key=lambda r: r["name"]),
            "note": "A snapshot of tankers broadcasting in the area now. Draught is what the crew enters; "
                    "'for orders' means no destination was declared."}


def digitraffic_get(path):
    import gzip
    import urllib.request
    req = urllib.request.Request(DT + path, headers={"Digitraffic-User": "SupplyMap/0.1", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)


def main(argv):
    if "--source" not in argv or argv[argv.index("--source") + 1] == "digitraffic":
        summary = digitraffic_snapshot(digitraffic_get, load_fleets())
        write(summary)
        z = summary["zones"][0]
        print(f"Gulf of Finland: {z['tankers']} tankers, {z['likely_loaded']} likely loaded, {z['moving']} moving")
        print(f"  heading to Russian oil ports: {summary['heading_to_russian_oil_ports']} {summary['by_russian_port']}")
        print(f"  no declared destination ('for orders'): {summary['no_declared_destination']}")
        print(f"  tracked-company ships: {[(r['name'], r['company']) for r in summary['tracked_ships']]}")
        return
    minutes = float(argv[argv.index("--minutes") + 1]) if "--minutes" in argv else 10
    print(f"Listening to {len(ZONES)} chokepoints for {minutes:g} min...")
    ships = asyncio.run(listen(minutes))
    summary = summarize(ships, minutes)
    write(summary)
    for z in summary["zones"]:
        print(f"  {z['zone']}: {z['tankers']} tankers, {z['likely_loaded']} likely loaded, {z['moving']} moving")
    print(f"  tracked-company ships seen: {len(summary['tracked_ships'])}")


if __name__ == "__main__":
    main(sys.argv)
