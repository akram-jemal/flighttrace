"""Read only the fields used in analysis. Never copy a whole raw log to results."""

import json
from pathlib import Path
import numpy as np
import pandas as pd

ZONE = "Asia/Dubai"
FLAGS = """osd.isOnGround osd.isVisionUsed osd.isGpsUsed camera.isPhoto
camera.isVideo rc.shutterButton vision.isBraking""".split()
NUMBERS = """osd.gpsNum osd.latitude osd.longitude osd.height osd.hSpeed osd.yaw
gimbal.pitch rc.aileronNormalized rc.elevatorNormalized rc.throttleNormalized
rc.rudderNormalized battery.chargeLevel battery.temperature""".split()
FIELDS = ["custom.dateTime", "osd.flycState", "camera.sdCardState", *FLAGS, *NUMBERS]


MAX_INCOMPLETE = 0.05
BOOLEANS = {True: True, False: False, "True": True, "False": False}
BOOLEANS |= {"true": True, "false": False}


def load(path):
    try:
        if path.suffix == ".json":
            frames = json.loads(path.read_text(encoding="utf8"))
            if not isinstance(frames, list):
                raise ValueError("expected a JSON array of decoded frames")
            return pd.json_normalize(frames)
        return pd.read_csv(path, usecols=lambda c: c in FIELDS, low_memory=False)
    except ValueError as error:
        raise ValueError(f"{path.name}: cannot read this file ({error})") from error


def read_frames(path: Path):
    """Return complete frames and their times. The index is the source frame number.

    Frames with a blank field are left out, never filled in. The caller reports how
    many were skipped. A file with too many of them is rejected.
    """
    data = load(path)
    missing = set(FIELDS) - set(data)
    if missing:
        raise ValueError(f"{path.name}: missing columns {', '.join(sorted(missing))}")
    data = data[FIELDS].reset_index(drop=True)
    blank = data.isna()
    incomplete = blank.any(axis=1)
    if incomplete.sum() > MAX_INCOMPLETE * len(data):
        raise ValueError(
            f"{path.name}: {incomplete.sum()} of {len(data)} frames have blank fields"
            f" ({', '.join(data.columns[blank.any()])}). The limit is {MAX_INCOMPLETE:.0%}"
        )
    data = data[~incomplete].copy()
    if len(data) < 2:
        raise ValueError(f"{path.name}: need at least two complete frames")

    def reject(bad, field, expected):
        if bad.any():
            row = bad.idxmax()
            raise ValueError(
                f"{path.name}: frame {row} (counting from zero) has {field} ="
                f" {str(data.at[row, field])[:40]!r}. Expected {expected}"
            )

    for k in FLAGS:
        values = data[k].map(BOOLEANS)
        reject(values.isna(), k, "True or False")
        data[k] = values.astype(bool)
    for k in NUMBERS:
        values = pd.to_numeric(data[k], errors="coerce")
        reject(~np.isfinite(values.astype(float)), k, "a finite number")
        data[k] = values
    mode = data["osd.flycState"].astype(str)
    reject(
        ~mode.str.fullmatch(r"[a-zA-Z0-9_ .()-]+").astype(bool),
        "osd.flycState",
        "a plain flight mode name",
    )
    k = "custom.dateTime"
    ts = pd.to_datetime(data[k], utc=True, format="ISO8601", errors="coerce")
    reject(ts.isna(), k, "an ISO 8601 time")
    ts = ts.dt.tz_convert(ZONE)
    reject(ts.diff() < pd.Timedelta(0), k, "a time no earlier than the frame before")
    if ts.iloc[-1] <= ts.iloc[0]:
        raise ValueError(f"{path.name}: all frames have the same time")
    data.attrs["skipped"] = int(incomplete.sum())
    return data, ts
