"""Command-line entry point for local reports."""

import argparse
from pathlib import Path
import re
import pandas as pd
from .analysis import analyze_flight, compare_media
from .figures import render

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def discover(folder):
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
            "Supply consecutive files starting at flight_1.csv or flight_1.json"
        )
    return [paths[i] for i in sorted(paths)]


def build(folder, output):
    if output.resolve() == folder.resolve():
        raise ValueError("Keep reports separate from inputs")
    flights = [analyze_flight(i, path) for i, path in enumerate(discover(folder), 1)]
    stats = [f.summary for f in flights]
    events = sorted(
        [e for f in flights for e in f.events], key=lambda e: e["start_gst"]
    )
    media = compare_media(folder / "media.csv", stats, events)
    results = output / "results"
    results.mkdir(exist_ok=True, parents=True)

    def save(name, rows, empty_columns=()):
        table = pd.DataFrame(rows) if rows else pd.DataFrame(columns=empty_columns)
        table.to_csv(results / f"{name}.csv", index=False, float_format="%.6f")

    save("quality", [f.quality for f in flights])
    save("flights", stats)
    save(
        "controls",
        [c for f in flights for c in f.controls],
        ["flight", "group", "airborne_s"],
    )
    save("events", events, ["flight", "event", "start_gst", "end_gst", "duration_s"])
    save(
        "media_comparison", media, ["sd_id", "file", "created_gst", "flight", "status"]
    )
    render([f.series for f in flights], media, results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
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
    args = parser.parse_args()
    try:
        build(args.input, args.output)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print("Open", args.output / "Open_FlightTrace.html")


if __name__ == "__main__":
    main()
