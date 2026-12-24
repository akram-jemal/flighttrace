"""Time-weighted measurements for one flight. Repeated timestamps retain row order."""

from dataclasses import dataclass
import hashlib
import re
import numpy as np
import pandas as pd
from .inputs import read_frames, ZONE

WINDOW = 5  # seconds after the card time in which an event can match a file
VIDEO_LAG = 2  # seconds from a shutter press to a recording change, from the sample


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
    source = d.index.to_numpy()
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
        skipped_incomplete_frames=d.attrs["skipped"],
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
        start_gst=clock(ts.iloc[0]),
        end_gst=clock(ts.iloc[-1]),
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
        peak_battery_c=col("battery.temperature").max(),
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
                    start_gst=clock(ts.iloc[a]),
                    end_gst=clock(ts.iloc[end]),
                    first_frame_zero_based=source[a],
                    last_frame_zero_based=source[b - 1],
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
        frame=source,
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


def read_inventory(path):
    try:
        records = pd.read_csv(path)
    except ValueError as error:
        raise ValueError(f"{path.name}: cannot read this file ({error})") from error
    if not {"id", "name", "flag", "created_gst"} <= set(records):
        raise ValueError(f"{path.name} requires the columns id,name,flag,created_gst")
    rows = []
    for line, r in enumerate(records.itertuples(), 1):

        def reject(reason):
            raise ValueError(f"{path.name}: record {line}: {reason}")

        if not str(r.id).isdigit():
            reject("id must be a whole number")
        if not isinstance(r.name, str) or not re.fullmatch(r"\w[\w. ()\[\]~+-]*", r.name):
            reject("name must be a simple filename without a folder")
        if r.flag not in (1, 2):
            reject("flag must be 1 (live) or 2 (unallocated)")
        t = pd.to_datetime(r.created_gst, errors="coerce")
        if pd.isna(t):
            reject("created_gst must be a date and time")
        t = t.tz_localize(ZONE) if t.tzinfo is None else t.tz_convert(ZONE)
        rows.append((r, t))
    return rows


def is_video(name):
    return name.lower().endswith(".mp4")


def media_columns(window):
    """Every column of media_comparison.csv, in order, whatever the data holds."""
    columns = ["id", "name", "created_gst", "card_status", "log_status", "flight"]
    for k in ["shutter", "photo"]:
        columns += [
            f"{k}_count_next_{window:g}s",
            f"{k}_forward_s",
            f"{k}_forward_gst",
            f"{k}_shared_with",
            f"{k}_nearest_gst",
            f"{k}_minus_card_s",
        ]
    return columns + ["video_nearest_gst", "video_minus_card_s", "video_end_minus_card_s"]


def compare_media(inventory, stats, events, window=WINDOW):
    """Keep unmatched entries. Never choose arbitrarily between overlapping logs."""
    media = []
    if not inventory.exists():
        return media
    for r, t in read_inventory(inventory):
        row = dict(
            id=r.id,
            name=r.name,
            created_gst=clock(t),
            card_status="deleted" if r.flag == 2 else "live",
        )
        matches = [
            s["flight"]
            for s in stats
            if pd.Timestamp(s["start_gst"]) <= t <= pd.Timestamp(s["end_gst"])
        ]
        flight = matches[0] if len(matches) == 1 else None
        row["log_status"] = (
            "in log" if flight else ("ambiguous" if matches else "outside logs")
        )
        row["flight"] = flight
        for k in ["Shutter", "Video" if is_video(r.name) else "Photo"]:
            candidates = [
                e for e in events if e["flight"] == flight and e["event"] == k
            ]
            key = k.lower()
            if flight and k != "Video":
                row[f"{key}_count_next_{window:g}s"] = 0
            if candidates:

                def delta(e):
                    return (pd.Timestamp(e["start_gst"]) - t).total_seconds()

                if k != "Video":
                    later = [e for e in candidates if 0 <= delta(e) <= window]
                    row[f"{key}_count_next_{window:g}s"] = len(later)
                    if later:
                        row[key + "_forward_s"] = delta(later[0])
                        row[key + "_forward_gst"] = later[0]["start_gst"]
                e = min(candidates, key=lambda e: abs(delta(e)))
                row[key + "_nearest_gst"] = e["start_gst"]
                row[key + "_minus_card_s"] = delta(e)
                if k == "Video":
                    row["video_end_minus_card_s"] = (
                        pd.Timestamp(e["end_gst"]) - t
                    ).total_seconds()
        media.append(row)
    for row in media:
        for k in ["shutter", "photo"]:
            match = (row["flight"], row.get(k + "_forward_gst"))
            if match[1]:
                row[k + "_shared_with"] = "; ".join(
                    other["name"]
                    for other in media
                    if other is not row
                    and (other["flight"], other.get(k + "_forward_gst")) == match
                )
    return media


def explain_presses(media, events):
    """Work backwards from each shutter press to a still or a recording change.

    A press with neither may be a photograph missing from the inventory. It may also
    be a press that the camera ignored, so treat it as a lead and not a finding.
    """
    rows = []
    for e in (e for e in events if e["event"] == "Shutter"):
        t = pd.Timestamp(e["start_gst"])
        stills = [
            m["name"]
            for m in media
            if m["flight"] == e["flight"]
            and m.get("shutter_forward_gst") == e["start_gst"]
            and not is_video(m["name"])
        ]
        changes = [
            (round((pd.Timestamp(v[edge]) - t).total_seconds(), 6), label)
            for v in events
            if v["event"] == "Video" and v["flight"] == e["flight"]
            for edge, label in [("start_gst", "start"), ("end_gst", "stop")]
        ]
        change = min((c for c in changes if 0 <= c[0] <= VIDEO_LAG), default=None)
        reasons = (["still"] if stills else []) + (["video"] if change else [])
        rows.append(
            dict(
                flight=e["flight"],
                shutter_gst=e["start_gst"],
                explained_by=" and ".join(reasons) or "nothing",
                stills="; ".join(stills),
                video_change=change[1] if change else "",
                video_lag_s=change[0] if change else None,
            )
        )
    return rows


def clock_offsets(media):
    """Summarize still offsets. Card times are assumed cut to whole seconds.

    A constant clock lag then gives offsets spread over less than one second, and the
    lag lies above max - 1 and at or below min. This ignores drift and sampling delay.
    An unmatched still may have a larger offset, so then no lag is given.
    """
    rows = []
    for k in ["Shutter", "Photo"]:
        stills = [m for m in media if m["flight"] and not is_video(m["name"])]
        key = k.lower() + "_forward_s"
        v = [m[key] for m in stills if key in m]
        if not v:
            continue
        low, high = min(v), max(v)
        steady = 1 < len(v) == len(stills) and high - low < 1
        rows.append(
            dict(
                signal=k,
                in_log_stills=len(stills),
                matched_stills=len(v),
                min_s=low,
                median_s=float(np.median(v)),
                max_s=high,
                spread_s=high - low,
                fits_constant_lag=steady,
                lag_above_s=high - 1 if steady else None,
                lag_at_most_s=low if steady else None,
            )
        )
    return rows
