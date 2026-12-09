"""Glue: player_id -> profile -> charts + text -> HTML -> PDF.

Each stage that's still a stub raises NotImplementedError. The pipeline
catches exactly that, records the stage as "pending", and carries on — the
report renders with a labelled placeholder where that section will go. So you
get a real PDF from day one and watch it fill in as you implement each stub.

Any OTHER exception propagates: a real bug should crash loudly, never be
quietly replaced with a placeholder.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np

from core.config import Config
from core.models import PlayerBio, PlayerProfile, ReportText
from core.text_utils import slugify
from data.aggregate_profile import build_bio, build_profile, season_reference_date
from data.resolve import AmbiguousPlayerError, PlayerNotFoundError, resolve_player
from data.sources import DataSource
from report import charts
from report.layout import render_html, write_html
from report.pdf import html_to_pdf, html_to_png
from report.plotting import apply_style, fig_to_svg
from report.text_engine import generate_text

log = logging.getLogger(__name__)

# (slot name, chart function). Order = order they're attempted.
CHARTS = (
    ("pizza", charts.pizza_chart),
    ("bars", charts.percentile_bars),
    ("action_map", charts.action_map),
    ("xt_map", charts.xt_zone_map),
    ("availability", charts.availability_strip),
    ("value_age", charts.value_age_chart),
    ("space", charts.space_panel),
)


class UsageError(Exception):
    """Something the user can fix (bad flag, stub not implemented yet, ...)."""


@dataclass
class ReportResult:
    bio: PlayerBio
    html_path: Path
    pdf_path: Path | None = None
    png_path: Path | None = None
    profile: PlayerProfile | None = None
    text: ReportText | None = None
    pending: dict[str, str] = field(default_factory=dict)


class _Stages:
    def __init__(self) -> None:
        self.pending: dict[str, str] = {}

    def run(self, name: str, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except NotImplementedError as e:
            self.pending[name] = str(e) or f"{fn.__module__}.{fn.__qualname__}"
            log.debug("pending: %s (%s)", name, self.pending[name])
            return None


# ---------------------------------------------------------------------------

def resolve_player_id(query: str, source: DataSource, season: str | None = None) -> str:
    try:
        res = resolve_player(query, source.players(), source.player_seasons(), season=season)
    except NotImplementedError:
        raise UsageError(
            "Name lookup isn't implemented yet (data/resolve.py, phase 03).\n"
            "Meanwhile use --player-id <id> or --random <n>."
        ) from None
    if res.status == "found":
        return res.player_id
    if res.status == "ambiguous":
        raise AmbiguousPlayerError(res)
    raise PlayerNotFoundError(res)


def random_player_ids(source: DataSource, season: str, n: int, min_minutes: int = 900,
                      seed: int | None = None) -> list[str]:
    ps = source.player_seasons()
    pool = ps[(ps["season"] == season) & (ps["minutes"] >= min_minutes)]["player_id"].to_numpy()
    if len(pool) == 0:
        raise UsageError(f"No players with >= {min_minutes} minutes in {season}")
    rng = np.random.default_rng(seed)
    return list(rng.choice(pool, size=min(n, len(pool)), replace=False))


def _methodology(cfg: Config, position_group: str) -> list[tuple[str, str]]:
    keys = cfg.pizza_sets.get(position_group) or [m.key for m in cfg.season_metrics][:10]
    return [(cfg.metric(k).label, cfg.metric(k).description) for k in keys]


def build_context(bio: PlayerBio, profile: PlayerProfile | None, charts_svg: dict[str, str],
                  text: ReportText | None, pending: dict[str, str], cfg: Config,
                  source: DataSource) -> dict:
    position_label = cfg.position_label(bio.position_group)
    peer = profile.peer_group if profile else None
    return {
        "bio": bio,
        "profile": profile,
        "charts": charts_svg,
        "text": text,
        "pending": pending,
        "position_label": position_label,
        "peer_text": peer.describe(position_label) if peer else None,
        "peer_widened": ", ".join(s.replace("_", " ") for s in peer.widening_steps) if peer else "",
        "percentiles_withheld": profile is not None and peer is None,
        "floor": cfg.peer_groups.widening.floor,
        "methodology": _methodology(cfg, bio.position_group),
        "is_mock": source.name == "mock",
        "source_name": source.name,
        "generated": date.today(),
        "season_ref": season_reference_date(bio.season),   # contract runway is measured from here
    }


def generate_report(
    source: DataSource,
    cfg: Config,
    *,
    player_id: str,
    season: str | None = None,
    out_dir: Path | None = None,
    pdf: bool = True,
    png: bool = False,
) -> ReportResult:
    season = season or cfg.season
    out_dir = out_dir or cfg.output_dir
    stages = _Stages()

    bio = build_bio(player_id, season, source)          # validates id + season early
    profile = stages.run("profile", build_profile, player_id, season, source, cfg)

    charts_svg: dict[str, str] = {}
    text = None
    if profile is not None:
        apply_style()
        for name, fn in CHARTS:
            fig = stages.run(name, fn, profile, cfg)
            if fig is not None:
                charts_svg[name] = fig_to_svg(fig)
        text = stages.run("text", generate_text, profile, cfg)
    else:
        waiting = f"waiting on build_profile — {stages.pending['profile']}"
        for name, _ in CHARTS:
            stages.pending[name] = waiting
        stages.pending["text"] = waiting

    context = build_context(bio, profile, charts_svg, text, stages.pending, cfg, source)
    stem = f"{slugify(bio.name)}_{season}"
    result = ReportResult(bio=bio, profile=profile, text=text, pending=stages.pending,
                          html_path=write_html(render_html(context, cfg), out_dir / f"{stem}.html"))
    if pdf:
        result.pdf_path = html_to_pdf(result.html_path, out_dir / f"{stem}.pdf", cfg.pdf)
    if png:
        result.png_path = html_to_png(result.html_path, out_dir / f"{stem}.png", cfg.pdf)
    return result
