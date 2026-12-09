"""Matplotlib plumbing shared by every chart: style, sizing, palette, SVG export.

Charts are drawn at their exact printed size (millimetres) and embedded in the
HTML as inline SVG, so text stays vector-sharp in the PDF and uses the same
font as the page around it.
"""

from __future__ import annotations

import io
import re
import uuid
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no GUI windows; must run before pyplot is imported

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.axes import Axes  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

MM = 1 / 25.4  # inches per millimetre

# Palette — matches the CSS variables in report/templates/report.css
INK = "#13201B"
MUTED = "#5F6F68"
GRID = "#DCE3DE"
SOFT = "#F3F6F4"
ACCENT = "#1F6F8B"
ACCENT_SOFT = "#8DB8C7"
STRENGTH = "#2A9D6F"
RISK = "#C0582F"
PITCH_LINE = "#AEBBB4"

FONT_STACK = ["Bahnschrift", "DIN Alternate", "Arial Narrow", "Segoe UI", "DejaVu Sans"]

# Chart area per slot, in mm (width, height). This is the layout contract with
# report/templates/report.css — if you resize a box there, resize it here too.
SIZES_MM: dict[str, tuple[float, float]] = {
    "pizza": (80, 86),
    "bars": (106, 86),
    "action_map": (93, 64),
    "xt_map": (93, 64),
    "availability": (190, 22),
    "value_age": (100, 56),
    "space": (86, 56),
}


def apply_style() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": FONT_STACK,
        "font.size": 7.5,
        "text.color": INK,
        "axes.titlesize": 8.5,
        "axes.titleweight": "bold",
        "axes.titlecolor": INK,
        "axes.labelsize": 7,
        "axes.labelcolor": MUTED,
        "axes.edgecolor": GRID,
        "axes.linewidth": 0.6,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": False,
        "grid.color": GRID,
        "grid.linewidth": 0.5,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "xtick.labelsize": 6.5,
        "ytick.labelsize": 6.5,
        "legend.fontsize": 6.5,
        "legend.frameon": False,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
        "svg.fonttype": "none",   # keep text as text in SVG -> browser renders with the real font
    })


def new_figure(slot: str | None = None, *, width_mm: float | None = None,
               height_mm: float | None = None, **subplot_kw) -> tuple[Figure, Axes]:
    """A figure sized for a report slot: new_figure("pizza") or new_figure(width_mm=.., height_mm=..)."""
    if slot is not None:
        width_mm, height_mm = SIZES_MM[slot]
    if width_mm is None or height_mm is None:
        raise ValueError("pass a slot name or both width_mm and height_mm")
    fig, ax = plt.subplots(figsize=(width_mm * MM, height_mm * MM), **subplot_kw)
    return fig, ax


def fig_to_svg(fig: Figure) -> str:
    """Render a figure to an inline-able <svg> string and close it.

    Strips the XML prolog and fixed width/height so CSS sizes it, and salts
    internal ids so several charts on one page can't collide.
    """
    buf = io.StringIO()
    with plt.rc_context({"svg.hashsalt": uuid.uuid4().hex, "svg.fonttype": "none"}):
        fig.savefig(buf, format="svg", transparent=True)
    plt.close(fig)
    svg = buf.getvalue()
    svg = svg[svg.index("<svg"):]
    head_end = svg.index(">")
    head = re.sub(r'\s(width|height)="[^"]*"', "", svg[:head_end])
    return head + svg[head_end:]


def save_png(fig: Figure, path: str | Path, dpi: int = 200) -> Path:
    """For previews and README images. Closes the figure."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return path
