"""Time-weighted measurements for one flight. Repeated timestamps retain row order."""

from dataclasses import dataclass
import hashlib
import re
import numpy as np
import pandas as pd
from .inputs import read_frames, ZONE


@dataclass
class Flight:
    summary: dict
    quality: dict
    controls: list
    events: list
    series: dict


def runs(mask):
    changes = np.diff(np.r_[0, np.asarray(mask, dtype=int), 0])
    return zip(np.where(changes == 1)[0], np.where(changes == -1)[0])


def clock(t):
    return t.isoformat(timespec="milliseconds")


def analyze_flight(i, path):
    """A state lasts until the next row. The final sample adds no duration."""
    controls, events = [], []
    d, ts = read_frames(path)
    x = (ts - ts.iloc[0]).dt.total_seconds().to_numpy()
    dt = np.diff(x, append=x[-1])

    def col(k):
        return d[k].to_numpy()

    air = ~col("osd.isOnGround")
    track = col("osd.flycState") == "ActiveTrack"
    video = col("camera.isVideo")
    photo = col("camera.isPhoto")
    shutter = col("rc.shutterButton")
    vision = col("osd.isVisionUsed")
    speed = col("osd.hSpeed")
    height = col("osd.height")
    sticks = np.array(
        [
            col("rc." + k + "Normalized")
            for k in ["aileron", "elevator", "throttle", "rudder"]
        ]
    )
    amp = np.abs(sticks).max(axis=0)

    def sec(mask):
        return dt[mask].sum()

    def count(mask):
        return len(list(runs(mask)))

    quality = dict(
        flight=i,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        frames=len(d),
        repeated_time_steps=(dt[:-1] == 0).sum(),
        max_step_s=dt.max(),
        gps_used_frames=col("osd.isGpsUsed").sum(),
        nonzero_coordinate_frames=(
            (col("osd.latitude") != 0) | (col("osd.longitude") != 0)
        ).sum(),
        max_satellites=col("osd.gpsNum").max(),
        low_speed_card_frames=(col("camera.sdCardState") == "LowSpeed").sum(),
    )
    summary = dict(
        flight=i,
        start=clock(ts.iloc[0]),
        end=clock(ts.iloc[-1]),
        span_s=x[-1],
        airborne_s=sec(air),
        active_track_s=sec(track),
        track_episodes=count(track),
        airborne_track_pct=100 * sec(air & track) / sec(air) if sec(air) else None,
        video_s=sec(video),
        video_in_track_s=sec(track & video),
        video_starts=count(video),
        photo_starts=count(photo),
        shutter_starts=count(shutter),
        vision_off_airborne_s=sec(air & ~vision),
        peak_relative_height_m=height.max(),
        peak_horizontal_mps=speed.max(),
        estimated_horizontal_travel_m=dt[air] @ speed[air],
        initial_charge_pct=col("battery.chargeLevel")[0],
        end_charge_pct=col("battery.chargeLevel")[-1],
        peak_battery_C=col("battery.temperature").max(),
    )
    for label, mask in [
        ("ActiveTrack", track),
        ("Other modes", ~track),
        ("Video", video),
    ]:
        m = air & mask
        if sec(m) == 0:
            continue
        controls.append(
            dict(
                flight=i,
                group=label,
                airborne_s=sec(m),
                mean_speed_mps=dt[m] @ speed[m] / sec(m),
                **{
                    f"stick_over_{v}_pct_of_time": 100
                    * sec(m & (amp > v / 100))
                    / sec(m)
                    for v in (5, 10, 20)
                },
                gimbal_pitch_min_deg=col("gimbal.pitch")[m].min(),
                gimbal_pitch_max_deg=col("gimbal.pitch")[m].max(),
            )
        )
    for kind, mask in [
        ("ActiveTrack", track),
        ("Video", video),
        ("Photo", photo),
        ("Shutter", shutter),
        ("Airborne", air),
        ("Vision off", ~vision),
        ("Braking", col("vision.isBraking")),
    ]:
        for a, b in runs(mask):
            end = min(b, len(x) - 1)
            events.append(
                dict(
                    flight=i,
                    event=kind,
                    start_gst=clock(ts[a]),
                    end_gst=clock(ts[end]),
                    first_frame_zero_based=a,
                    last_frame_zero_based=b - 1,
                    duration_s=x[end] - x[a],
                    track_overlap_s=dt[a:b] @ track[a:b],
                    mode_at_start=col("osd.flycState")[a],
                    height_m=height[a],
                    speed_mps=speed[a],
                    gimbal_pitch_deg=col("gimbal.pitch")[a],
                    peak_stick_fraction=amp[a:b].max(),
                )
            )
    series = dict(
        date=np.array(ts.iloc[0].date().isoformat()),
        x=x,
        height=height,
        speed=speed,
        yaw=col("osd.yaw"),
        pitch=col("gimbal.pitch"),
        charge=col("battery.chargeLevel"),
        temp=col("battery.temperature"),
        sticks=sticks,
        track=track,
        video=video,
        photo=photo,
        shutter=shutter,
        mode=col("osd.flycState"),
        time=ts.dt.strftime("%H:%M:%S.%f").str[:-3].to_numpy(),
    )

    return Flight(summary, quality, controls, events, series)


def compare_media(inventory, stats, events):
    """Keep unmatched entries. Never choose arbitrarily between overlapping logs."""
    media = []
    if not inventory.exists():
        return media
    records = pd.read_csv(inventory)
    if not {"id", "name", "flag", "created_gst"} <= set(records):
        raise ValueError("media.csv requires id,name,flag,created_gst")
    for r in records.itertuples():
        if (
            r.flag not in (1, 2)
            or not str(r.id).isdigit()
            or not isinstance(r.name, str)
            or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_. -]*", r.name)
        ):
            raise ValueError("Invalid SD record")
        t = pd.Timestamp(r.created_gst)
        if pd.isna(t):
            raise ValueError("Missing SD timestamp")
        t = t.tz_localize(ZONE) if t.tzinfo is None else t.tz_convert(ZONE)
        row = dict(
            sd_id=r.id,
            file=r.name,
            created_gst=clock(t),
            allocation="unallocated" if r.flag == 2 else "allocated",
        )
        matches = [
            s["flight"]
            for s in stats
            if pd.Timestamp(s["start"]) <= t <= pd.Timestamp(s["end"])
        ]
        flight = matches[0] if len(matches) == 1 else None
        row["status"] = (
            "in log" if flight else ("ambiguous" if matches else "outside logs")
        )
        row["flight"] = flight
        for k in ["Shutter", "Video" if r.name.lower().endswith(".mp4") else "Photo"]:
            candidates = [
                e for e in events if e["flight"] == flight and e["event"] == k
            ]
            if flight and k != "Video":
                row[k + "_count_next_5s"] = 0
            if candidates:

                def delta(e):
                    return (pd.Timestamp(e["start_gst"]) - t).total_seconds()

                if k != "Video":
                    later = [event for event in candidates if 0 <= delta(event) <= 5]
                    row[k + "_count_next_5s"] = len(later)
                    if later:
                        row[k + "_forward_s"] = delta(later[0])
                e = min(candidates, key=lambda e: abs(delta(e)))
                row[k + "_nearest_gst"] = e["start_gst"]
                row[k + "_minus_sd_s"] = delta(e)
                if k == "Video":
                    row["Video_end_minus_sd_s"] = (
                        pd.Timestamp(e["end_gst"]) - t
                    ).total_seconds()
        media.append(row)

    return media
