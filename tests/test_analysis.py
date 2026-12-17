"""Regression tests from the lab and edge cases for independent data."""

import json
from pathlib import Path
import tempfile
import unittest
import pandas as pd
from flighttrace.__main__ import SAMPLES, discover
from flighttrace.analysis import analyze_flight, compare_media, runs
from flighttrace.inputs import FIELDS, read_frames


class CaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        flights = [analyze_flight(i, p) for i, p in enumerate(discover(SAMPLES), 1)]
        cls.events = [e for f in flights for e in f.events]
        cls.stats = [f.summary for f in flights]
        cls.quality = [f.quality for f in flights]

    def test_samples(self):
        self.assertEqual([q["frames"] for q in self.quality], [6692, 2464, 1382])
        self.assertEqual(sum(q["repeated_time_steps"] for q in self.quality), 275)
        for path in discover(SAMPLES):
            data = pd.read_csv(path)
            self.assertTrue(
                data[["osd.latitude", "osd.longitude", "osd.gpsNum"]].eq(0).all().all()
            )
            self.assertEqual(set(data), set(FIELDS))

    def test_recordings(self):
        clips = [e for e in self.events if e["event"] == "Video"]
        self.assertEqual(
            [round(e["duration_s"], 3) for e in clips], [26.125, 2.970, 50.228]
        )
        for e in clips:
            self.assertAlmostEqual(e["duration_s"], e["track_overlap_s"])
        self.assertAlmostEqual(sum(s["active_track_s"] for s in self.stats), 670.197)

    def test_stills(self):
        rows = compare_media(SAMPLES / "media.csv", self.stats, self.events)
        stills = [r for r in rows if r["flight"] and not r["file"].endswith(".MP4")]
        self.assertEqual(len(stills), 13)
        self.assertTrue(all(r["Shutter_count_next_5s"] == 1 for r in stills))
        self.assertEqual(
            [r["sd_id"] for r in stills if not r["Photo_count_next_5s"]],
            [96, 110, 118, 124],
        )

    def test_no_inventory_or_ambiguous_logs(self):
        self.assertEqual(
            compare_media(SAMPLES / "absent.csv", self.stats, self.events), []
        )
        rows = compare_media(SAMPLES / "media.csv", self.stats * 2, self.events)
        self.assertEqual(rows[0]["status"], "outside logs")
        self.assertEqual(rows[1]["status"], "ambiguous")
        self.assertIsNone(rows[1]["flight"])

    def test_edges(self):
        self.assertEqual(list(runs([True, True, False, True])), [(0, 2), (3, 4)])
        self.assertEqual(list(runs([False, False])), [])

    def test_nested_json_and_reversed_times(self):
        data = pd.read_csv(SAMPLES / "flight_1.csv", nrows=5)
        frames = []
        for row in data.to_dict(orient="records"):
            frame = {}
            for name, value in row.items():
                group, field = name.split(".")
                frame.setdefault(group, {})[field] = value
            frames.append(frame)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "flight_1.json"
            path.write_text(json.dumps(frames))
            self.assertEqual(len(read_frames(path)[0]), 5)
            path.write_text(json.dumps(frames[::-1]))
            with self.assertRaises(ValueError):
                read_frames(path)
