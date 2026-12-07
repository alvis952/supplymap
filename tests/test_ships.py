"""Offline tests for ships.py with hand-made AIS messages in aisstream.io's format."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ships as S  # noqa: E402

FLEETS = {"FRONT ALTAIR": "Frontline"}


def pos(mmsi, name, lat, lon, sog):
    return {"MessageType": "PositionReport", "MetaData": {"MMSI": mmsi, "ShipName": name},
            "Message": {"PositionReport": {"Latitude": lat, "Longitude": lon, "Sog": sog}}}


def static(mmsi, name, typ, draught, dest):
    return {"MessageType": "ShipStaticData", "MetaData": {"MMSI": mmsi, "ShipName": name},
            "Message": {"ShipStaticData": {"Type": typ, "MaximumStaticDraught": draught, "Destination": dest}}}


class Tests(unittest.TestCase):
    def test_zones(self):
        self.assertEqual(S.zone_of(26.5, 56.3), "Strait of Hormuz")
        self.assertEqual(S.zone_of(29.3, -94.7), "US Gulf Coast")
        self.assertIsNone(S.zone_of(0, 0))

    def test_tracked_loaded_tanker_in_hormuz(self):
        ships = {}
        for m in [static(1, "FRONT ALTAIR  ", 80, 20.5, "NINGBO"), pos(1, "FRONT ALTAIR", 26.4, 56.5, 12.1),
                  static(2, "SOME CARGO", 70, 9.0, "DUBAI"), pos(2, "SOME CARGO", 26.0, 56.0, 10),
                  static(3, "EMPTY ONE", 84, 10.5, "RAS TANURA"), pos(3, "EMPTY ONE", 26.1, 56.2, 0.5)]:
            S.handle(m, ships, FLEETS, now="t")
        self.assertEqual(ships[1]["company"], "Frontline")
        z = {x["zone"]: x for x in S.summarize(ships, 1)["zones"]}["Strait of Hormuz"]
        self.assertEqual((z["tankers"], z["likely_loaded"], z["moving"]), (2, 1, 1))
        self.assertEqual([s["name"] for s in S.summarize(ships, 1)["tracked_ships"]], ["FRONT ALTAIR"])


class DigitrafficTests(unittest.TestCase):
    def test_snapshot_counts_russian_ports_and_fleets(self):
        vessels = [{"mmsi": 1, "name": "FRONT ALTAIR", "shipType": 80, "destination": "RU ULU", "draught": 105},
                   {"mmsi": 2, "name": "X", "shipType": 84, "destination": "FOR ORDERS", "draught": 160},
                   {"mmsi": 3, "name": "BULKER", "shipType": 70, "destination": "RUULU", "draught": 90}]
        locs = {"features": [{"mmsi": 1, "geometry": {"coordinates": [27.0, 60.0]}, "properties": {"sog": 11.5}}]}
        snap = S.digitraffic_snapshot(lambda p: vessels if p == "vessels" else locs, FLEETS)
        self.assertEqual(snap["zones"][0]["tankers"], 2)
        self.assertEqual(snap["by_russian_port"], {"Ust-Luga": 1})
        self.assertEqual(snap["no_declared_destination"], 1)
        self.assertEqual(snap["zones"][0]["likely_loaded"], 1)
        self.assertEqual(snap["tracked_ships"][0]["company"], "Frontline")


if __name__ == "__main__":
    unittest.main()
