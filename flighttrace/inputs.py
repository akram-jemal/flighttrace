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


def read_frames(path: Path):
    if path.suffix == ".json":
        frames = json.loads(path.read_text(encoding="utf8"))
        if not isinstance(frames, list):
            raise ValueError("Expected a JSON array of decoded frames")
        data = pd.json_normalize(frames)
    else:
        data = pd.read_csv(path, usecols=lambda c: c in FIELDS, low_memory=False)
    missing = set(FIELDS) - set(data)
    if missing:
        raise ValueError(f"{path.name}: missing {sorted(missing)}")
    data = data[FIELDS].copy()
    if len(data) < 2 or data.isna().any().any():
        raise ValueError(f"{path.name}: need at least two complete frames")
    for k in FLAGS:
        if not data[k].isin([True, False]).all():
            raise ValueError(f"Invalid boolean in {k}")
        data[k] = data[k].astype(bool)
    for k in NUMBERS:
        data[k] = pd.to_numeric(data[k], errors="raise")
        if not np.isfinite(data[k]).all():
            raise ValueError(f"Non-finite value in {k}")
    if not data["osd.flycState"].astype(str).str.fullmatch(r"[a-zA-Z0-9_ .()-]+").all():
        raise ValueError("Unexpected flight mode")
    ts = pd.to_datetime(
        data["custom.dateTime"], utc=True, format="ISO8601"
    ).dt.tz_convert(ZONE)
    if ts.isna().any() or not ts.is_monotonic_increasing or ts.iloc[-1] <= ts.iloc[0]:
        raise ValueError("Expected ordered timestamps with positive elapsed time")
    return data, ts
