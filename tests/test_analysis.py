"""Regression tests from the lab and edge cases for independent data."""

import json
from pathlib import Path
import tempfile
import unittest
import pandas as pd
from flighttrace.__main__ import SAMPLES, build, discover
from flighttrace.analysis import (
    analyze_flight,
    clock_offsets,
    compare_media,
    explain_presses,
    runs,
)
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
        stills = [r for r in rows if r["flight"] and not r["name"].endswith(".MP4")]
        self.assertEqual(len(stills), 13)
        self.assertTrue(all(r["shutter_count_next_5s"] == 1 for r in stills))
        self.assertEqual(
            [r["id"] for r in stills if not r["photo_count_next_5s"]],
            [96, 110, 118, 124],
        )

    def test_no_inventory_or_ambiguous_logs(self):
        self.assertEqual(
            compare_media(SAMPLES / "absent.csv", self.stats, self.events), []
        )
        rows = compare_media(SAMPLES / "media.csv", self.stats * 2, self.events)
        self.assertEqual(rows[0]["log_status"], "outside logs")
        self.assertEqual(rows[1]["log_status"], "ambiguous")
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

    def test_every_sample_press_is_explained(self):
        media = compare_media(SAMPLES / "media.csv", self.stats, self.events)
        presses = explain_presses(media, self.events)
        reasons = [p["explained_by"] for p in presses]
        self.assertEqual(reasons.count("still"), 13)
        self.assertEqual(reasons.count("video"), 5)
        self.assertEqual(len(reasons), 18)
        self.assertFalse(any(r.get("shutter_shared_with") for r in media))
        fewer = [m for m in media if m["name"] != "_JI_0077.JPG"]
        loose = [
            p["shutter_gst"]
            for p in explain_presses(fewer, self.events)
            if p["explained_by"] == "nothing"
        ]
        self.assertEqual(loose, ["2026-12-17T10:37:50.743+04:00"])

    def test_clock_offsets(self):
        media = compare_media(SAMPLES / "media.csv", self.stats, self.events)
        shutter = clock_offsets(media)[0]
        self.assertEqual(shutter["matched_stills"], 13)
        self.assertTrue(shutter["fits_constant_lag"])
        self.assertAlmostEqual(shutter["median_s"], 2.505)
        self.assertAlmostEqual(shutter["lag_above_s"], 2.101)
        self.assertAlmostEqual(shutter["lag_at_most_s"], 2.203)
        media = compare_media(SAMPLES / "media.csv", self.stats, self.events, 3)
        self.assertFalse(clock_offsets(media)[0]["fits_constant_lag"])

    def test_window_and_shared_press(self):
        rows = compare_media(SAMPLES / "media.csv", self.stats, self.events, 3)
        stills = [r for r in rows if r["flight"] and not r["name"].endswith(".MP4")]
        self.assertEqual(sum(r["shutter_count_next_3s"] for r in stills), 11)
        self.assertEqual(sum(r["photo_count_next_3s"] for r in stills), 3)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "media.csv"
            path.write_text(
                "id,name,flag,created_gst\n"
                "1,A (1).JPG,1,2026-12-17 10:33:49\n2,B.JPG,1,2026-12-17 10:33:50\n"
            )
            rows = compare_media(path, self.stats, self.events)
            self.assertEqual(
                [r["shutter_shared_with"] for r in rows], ["B.JPG", "A (1).JPG"]
            )

    def test_blank_and_invalid_frames(self):
        data = pd.read_csv(SAMPLES / "flight_1.csv", nrows=100).astype(object)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "flight_1.csv"
            data.loc[5, ["camera.sdCardState", "camera.isPhoto"]] = None
            data.loc[50:, "osd.isOnGround"] = False
            data.to_csv(path, index=False)
            flight = analyze_flight(1, path)
            self.assertEqual(flight.quality["skipped_incomplete_frames"], 1)
            self.assertEqual(flight.quality["frames"], 99)
            airborne = next(e for e in flight.events if e["event"] == "Airborne")
            self.assertEqual(airborne["first_frame_zero_based"], 50)
            self.assertEqual(airborne["last_frame_zero_based"], 99)
            data.loc[20, "osd.yaw"] = "abc"
            data.to_csv(path, index=False)
            with self.assertRaisesRegex(ValueError, "flight_1.csv: frame 20 .*osd.yaw"):
                read_frames(path)
            data.loc[30:60, "osd.yaw"] = None
            data.to_csv(path, index=False)
            with self.assertRaisesRegex(ValueError, "blank fields"):
                read_frames(path)

    def test_full_report(self):
        with tempfile.TemporaryDirectory() as folder:
            lines = build(SAMPLES, Path(folder))
            self.assertIn("18 of 18", " ".join(lines))
            self.assertFalse(any("Warning" in line for line in lines))
            names = {p.name for p in (Path(folder) / "results").iterdir()}
            self.assertLessEqual({"Figures.pdf", "05_shutter.png"}, names)
            page = (Path(folder) / "Open_FlightTrace.html").read_text(encoding="utf8")
            self.assertNotIn("DATA_HERE", page)
            self.assertIn("_JI_0077.JPG", page)

    def test_columns_do_not_depend_on_the_data(self):
        headers = []
        for inventory in [
            None,
            "id,name,flag,created_gst\n1,A.JPG,1,2020-01-01 00:00:00\n",
            (SAMPLES / "media.csv").read_text(),
        ]:
            with tempfile.TemporaryDirectory() as folder:
                source, output = Path(folder) / "in", Path(folder) / "out"
                source.mkdir()
                frames = (SAMPLES / "flight_3.csv").read_text().splitlines()[:50]
                (source / "flight_1.csv").write_text("\n".join(frames))
                if inventory:
                    (source / "media.csv").write_text(inventory)
                build(source, output)
                headers.append(
                    {
                        p.name: p.read_text().splitlines()[0]
                        for p in (output / "results").glob("*.csv")
                    }
                )
        self.assertEqual(headers[0], headers[1])
        self.assertEqual(headers[0], headers[2])
        for header in headers[0].values():
            self.assertEqual(header, header.lower())
