"""Jinja2 rendering: report context dict -> HTML string.

Templates live in report/templates/. The CSS is inlined into the HTML so the
file renders identically when opened directly, printed, or screenshotted.
"""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from core.bands import band_color, band_word
from core.config import Config
from core.paths import TEMPLATES_DIR
from core.text_utils import ordinal


def _missing(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v))


def fmt_eur(v) -> str:
    if _missing(v):
        return "–"
    if v >= 1e6:
        return f"€{v / 1e6:.1f}m"
    return f"€{v / 1e3:.0f}k"


def fmt_month_year(d: date | None) -> str:
    return "–" if d is None else d.strftime("%b %Y")


def fmt_int(v) -> str:
    return "–" if _missing(v) else f"{int(v):,}"


def fmt_metric(v, unit: str) -> str:
    if _missing(v):
        return "–"
    return f"{v:.0f}%" if unit == "pct" else f"{v:.2f}"


def years_until(d: date | None, ref: date) -> str:
    if d is None:
        return ""
    yrs = (d - ref).days / 365.25
    return "expired" if yrs < 0 else f"{yrs:.1f} yrs left"


def make_env(cfg: Config) -> Environment:
    env = Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(["html", "j2"]),
        undefined=StrictUndefined,          # typo in a template variable -> error, not blank
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters.update({
        "eur": fmt_eur,
        "month_year": fmt_month_year,
        "int": fmt_int,
        "ordinal": ordinal,
        "metric": fmt_metric,
        "band_color": lambda p: band_color(p, cfg.bands),
        "band_word": lambda p: band_word(p, cfg.bands),
    })
    env.globals["years_until"] = years_until
    return env


def render_html(context: dict, cfg: Config, template: str = "report.html.j2") -> str:
    return make_env(cfg).get_template(template).render(**context)


def write_html(html: str, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path
