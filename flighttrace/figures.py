"""Publication figures and self-contained frame explorer."""

import json
from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import numpy as np
import pandas as pd

ink, sea, rust, blue = "#17324a", "#007868", "#b44321", "#315dae"
plt.rcParams.update(
    {
        "font.size": 10,
        "text.color": ink,
        "axes.labelcolor": ink,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#afbfcb",
        "pdf.fonttype": 42,
        "axes.titleweight": "bold",
    }
)


def render(fs, media, out, window):
    pdf = PdfPages(out / "Figures.pdf")

    def save(fig, name, title, sub, foot):
        fig.text(0.04, 0.946, title, fontsize=17, weight="bold")
        fig.text(0.04, 0.902, sub, fontsize=10)
        fig.text(0.04, 0.033, foot, fontsize=9)
        fig.subplots_adjust(top=0.82, bottom=0.15, left=0.13, right=0.97, hspace=0.45)
        pdf.savefig(fig)
        fig.savefig(out / (name + ".png"), dpi=300)
        plt.close(fig)

    fig, axes = plt.subplots(len(fs), 1, figsize=(11, 3.5 + 1.2 * len(fs)), sharex=True)
    axes = np.atleast_1d(axes)
    for i, (ax, f) in enumerate(zip(axes, fs)):
        x = f["x"]
        ax.axvspan(0, x[-1], color="#f0f4f7")
        for y, k, c in [
            (3, "track", sea),
            (2, "video", rust),
            (1, "photo", blue),
            (0, "shutter", ink),
        ]:
            b = f[k].astype(int)
            starts = np.flatnonzero(np.diff(np.r_[0, b]) == 1)
            ends = np.flatnonzero(np.diff(np.r_[b, 0]) == -1)
            for a, z in zip(starts, ends):
                if y >= 2:
                    ax.broken_barh(
                        [(x[a], x[min(z + 1, len(x) - 1)] - x[a])],
                        (y - 0.31, 0.62),
                        color=c,
                    )
                else:
                    ax.plot(x[a], y, "|", color=c, ms=12, mew=1.8)
        ax.set(
            yticks=range(4),
            yticklabels=["Shutter press", "Photo flag", "Recording", "ActiveTrack"],
            ylim=(-0.6, 3.6),
            xlim=(0, max(log["x"][-1] for log in fs) * 1.01),
        )
        ax.set_title(
            f"Flight {i+1}    /    {f['time'][0]} GST", loc="left", fontsize=10
        )
    axes[-1].set_xlabel("Seconds from each log start")
    save(
        fig,
        "01_timeline",
        "Tracking and camera activity",
        "Orange bars show recording intervals. Grey shading marks each log span.",
        "Ticks show transitions into the active state. A shutter press can also control video. Times are sampled observations.",
    )
    for i, f in enumerate(fs, 1):
        fig, axes = plt.subplots(5, 1, figsize=(11, 8), sharex=True)
        x = f["x"]
        for ax, key, label, color in zip(
            axes,
            ["height", "speed", "pitch", "yaw", "sticks"],
            ["Height (m)", "Speed (m/s)", "Gimbal (°)", "Yaw (°)", "RC fraction"],
            [ink, sea, blue, ink, rust],
        ):
            y = f[key] if key != "sticks" else np.max(np.abs(f[key]), axis=0)
            if key == "yaw":
                y = np.rad2deg(np.unwrap(np.deg2rad(y)))
            ax.fill_between(
                x,
                0,
                1,
                where=f["track"],
                step="post",
                transform=ax.get_xaxis_transform(),
                color="#d8efe9",
            )
            ax.fill_between(
                x,
                0,
                1,
                where=f["video"],
                step="post",
                transform=ax.get_xaxis_transform(),
                color="#ffd4bc",
            )
            ax.plot(x, y, color=color, lw=1)
            ax.set(xlim=(0, x[-1]), ylabel=label)
            ax.grid(axis="y", alpha=0.18)
        axes[0].set_ylim(
            min(-0.15, f["height"].min() - 0.1), max(2.4, f["height"].max() + 0.2)
        )
        axes[1].set_ylim(0, max(3.5, f["speed"].max() * 1.05))
        axes[4].set_ylim(0, 1.07)
        axes[-1].set_xlabel("Elapsed seconds")
        save(
            fig,
            f"{i+1:02d}_flight_{i}",
            f"Flight {i}    /    Motion and control inputs",
            f"{f['time'][0]} – {f['time'][-1]} GST     •     Green shading = ActiveTrack     •     Orange shading = video recording",
            "Relative height, horizontal speed, gimbal pitch, unwrapped aircraft yaw and largest absolute normalized stick input. Yaw is aircraft orientation.",
        )
    m = (
        pd.DataFrame(media)
        if media
        else pd.DataFrame(columns=["name", "created_gst", "flight"])
    )
    m = m.sort_values("created_gst")
    m = m[
        m["name"].str.lower().str.endswith((".jpg", ".jpeg", ".pdf")) & m.flight.notna()
    ].copy()
    fig, ax = plt.subplots(figsize=(max(11, len(m) * 0.8), 6.4))
    ax.tick_params(axis="x", labelsize=8)
    for field, label, c, marker in [
        ("Shutter", "Shutter press", sea, "o"),
        ("Photo", "Photo flag", rust, "^"),
    ]:
        name = field.lower() + "_forward_s"
        y = m[name].to_numpy(float) if name in m else np.full(len(m), np.nan)
        ax.scatter(np.arange(len(m)), y, s=70, c=c, marker=marker, label=label, zorder=3)
        for j in np.flatnonzero(np.isfinite(y)):
            ax.annotate(
                f"{y[j]:.2f}", (j, y[j]), (9, 0), textcoords="offset points", fontsize=8,
                va="center",
            )
    ax.set(
        xticks=range(len(m)),
        xticklabels=[Path(s).stem for s in m["name"]],
        xlim=(-0.6, max(len(m), 1) - 0.2),
        ylabel="Seconds after card time",
        xlabel="Card filename",
    )
    if m.empty:
        ax.text(
            0.5,
            0.5,
            "No in-log stills in the supplied inventory",
            ha="center",
            transform=ax.transAxes,
        )
    else:
        ax.legend(loc="lower right", bbox_to_anchor=(1, 1), ncols=2, frameon=False)
    ax.grid(alpha=0.18)
    save(
        fig,
        f"{len(fs)+2:02d}_shutter",
        "Shutter presses and photo flags near card times",
        f"Each column shows the first event in the next {window:g} seconds of the same log.",
        "Exploratory window. A missing marker means no qualifying event. Timing alone cannot establish file identity.",
    )
    pdf.close()
    write_viewer(fs, media, out.parent, window)


def write_viewer(fs, media, destination, window):
    bundle = []
    for f in fs:
        bundle.append({k: v.tolist() for k, v in f.items()})
    template = Path(__file__).with_name("viewer.html.in").read_text(encoding="utf8")
    data = dict(logs=bundle, media=media, window=window)
    (destination / "Open_FlightTrace.html").write_text(
        template.replace(
            "DATA_HERE", json.dumps(data, allow_nan=False).replace("</", "<\\/")
        ),
        encoding="utf8",
    )
