"""Command-line entry point for local reports."""

import argparse
from pathlib import Path
import re
import webbrowser
import pandas as pd
from .analysis import (
    WINDOW,
    analyze_flight,
    clock_offsets,
    compare_media,
    explain_presses,
    is_video,
    media_columns,
)
from .figures import render

SAMPLES = Path(__file__).resolve().parents[1] / "samples"

CONTROL_COLUMNS = """flight group airborne_s mean_speed_mps stick_over_5_pct_of_time
stick_over_10_pct_of_time stick_over_20_pct_of_time gimbal_pitch_min_deg
gimbal_pitch_max_deg""".split()
EVENT_COLUMNS = """flight event start_gst end_gst first_frame_zero_based
last_frame_zero_based duration_s track_overlap_s mode_at_start height_m speed_mps
gimbal_pitch_deg peak_stick_fraction""".split()
PRESS_COLUMNS = """flight shutter_gst explained_by stills video_change
video_lag_s""".split()
CLOCK_COLUMNS = """signal in_log_stills matched_stills min_s median_s max_s spread_s
fits_constant_lag lag_above_s lag_at_most_s""".split()


def discover(folder):
    if not folder.is_dir():
        raise ValueError(f"No input folder at {folder}")
    paths = {}
    for path in folder.glob("flight_*"):
        match = re.fullmatch(r"flight_([1-9][0-9]*)\.(csv|json)", path.name)
        if match:
            number = int(match[1])
            if number in paths:
                raise ValueError(f"Choose one format for flight {number}")
            paths[number] = path
    if not paths or sorted(paths) != list(range(1, len(paths) + 1)):
        raise ValueError(
            f"{folder} needs files numbered from flight_1.csv or flight_1.json without"
            f" gaps. Found: {', '.join(p.name for p in paths.values()) or 'none'}"
        )
    return [paths[i] for i in sorted(paths)]


def build(folder, output, window=WINDOW):
    if output.resolve() == folder.resolve():
        raise ValueError("Keep reports separate from inputs")
    flights = [analyze_flight(i, path) for i, path in enumerate(discover(folder), 1)]
    stats = [f.summary for f in flights]
    events = sorted(
        [e for f in flights for e in f.events], key=lambda e: e["start_gst"]
    )
    media = compare_media(folder / "media.csv", stats, events, window)
    presses = explain_presses(media, events)
    offsets = clock_offsets(media)
    results = output / "results"
    results.mkdir(exist_ok=True, parents=True)
    before = {p: p.stat().st_mtime_ns for p in results.iterdir()}

    def save(name, rows, columns=None):
        table = pd.DataFrame(rows, columns=columns)
        for name_ in table:
            if name_ == "flight" or "_count_next_" in name_:
                table[name_] = table[name_].astype("Int64")
        table.to_csv(results / f"{name}.csv", index=False, float_format="%.6f")

    save("quality", [f.quality for f in flights])
    save("flights", stats)
    save(
        "controls",
        [c for f in flights for c in f.controls],
        CONTROL_COLUMNS,
    )
    save("events", events, EVENT_COLUMNS)
    save(
        "media_comparison", media, media_columns(window)
    )
    save("shutter_presses", presses, PRESS_COLUMNS)
    save("clock_offsets", offsets, CLOCK_COLUMNS)
    render([f.series for f in flights], media, results, window)
    stale = [p.name for p, m in before.items() if p.stat().st_mtime_ns == m]
    return describe(flights, media, presses, offsets, window, stale)


def describe(flights, media, presses, offsets, window, stale):
    lines = []
    for f in flights:
        s, q = f.summary, f.quality
        lines.append(
            f"Flight {s['flight']}: {q['frames']:,} frames, {s['airborne_s']:.0f} s airborne,"
            f" {s['video_s']:.0f} s video, {s['shutter_starts']} shutter presses,"
            f" {s['photo_starts']} photo flags"
        )
        if q["skipped_incomplete_frames"]:
            lines.append(
                f"  Warning: skipped {q['skipped_incomplete_frames']} frames with blank"
                " fields. A short event could be hidden there"
            )
        if q["max_step_s"] > 1:
            lines.append(f"  Warning: largest gap between frames is {q['max_step_s']:.1f} s")
    if media:
        stills = [m for m in media if m["flight"] and not is_video(m["name"])]
        found = {k: sum(k + "_forward_s" in m for m in stills) for k in ("shutter", "photo")}
        lines.append(
            f"Card: {len(stills)} stills fall inside a log. Within {window:g} s,"
            f" {found['shutter']} had a shutter press and {found['photo']} a photo flag"
        )
        shared = [m["name"] for m in stills if m.get("shutter_shared_with")]
        if shared:
            lines.append(f"  Warning: files share a shutter press: {', '.join(shared)}")
        loose = sum(p["explained_by"] == "nothing" for p in presses)
        lines.append(
            f"Shutter: {len(presses) - loose} of {len(presses)} presses line up with a"
            " still or a recording change"
        )
        for o in offsets:
            if o["signal"] == "Shutter" and o["fits_constant_lag"]:
                lines.append(
                    f"Clock: offsets fit a card clock {o['lag_above_s']:.2f} to"
                    f" {o['lag_at_most_s']:.2f} s behind the phone, if card times are"
                    " cut to whole seconds"
                )
    if stale:
        lines.append(f"Warning: older files remain in results: {', '.join(sorted(stale))}")
    return lines


def seconds(text):
    value = float(text)
    if not 0 < value <= 3600:
        raise ValueError
    return value


def main():
    parser = argparse.ArgumentParser(
        prog="python -m flighttrace",
        description="Compare DJI Fly flight logs with files found on a memory card.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=SAMPLES,
        help="Directory of numbered logs and optional media.csv",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("report"),
        help="Use a separate directory for each case",
    )
    parser.add_argument(
        "--window",
        type=seconds,
        default=WINDOW,
        metavar="SECONDS",
        help="How long after the card time an event can match (default: %(default)s)",
    )
    parser.add_argument(
        "--open", action="store_true", help="Open the viewer when it is ready"
    )
    args = parser.parse_args()
    try:
        lines = build(args.input, args.output, args.window)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    viewer = args.output / "Open_FlightTrace.html"
    print(*lines, f"Open {viewer}", sep="\n")
    if args.open:
        webbrowser.open(viewer.resolve().as_uri())


if __name__ == "__main__":
    main()
