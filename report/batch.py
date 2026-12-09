"""
Shortlist batch reports.                                   PHASE 08 · YOU BUILD THIS
=================================================================================

WHAT THIS DOES
  Nobody scouts one player — they choose between five. This turns a shortlist
  CSV into one PDF: a comparison page up front, then each player's full report.

      python generate_report.py --shortlist examples/shortlist_mock.csv

  read_shortlist() is done for you. CSV columns (all optional, but each row
  needs `player` or `player_id`):
      player,player_id,season

TODO
  [ ] 1. generate_shortlist: for each entry, resolve to a player_id (reuse
         report.pipeline.resolve_player_id) and call report.pipeline.generate_report.
         One bad row must NOT kill the batch: log it, skip it, list the
         failures at the end.
  [ ] 2. build_comparison(profiles, cfg) -> dict for shortlist.html.j2:
           players   list of bios (column headers)
           matrix    rows = metrics, cells = percentile per player (band colour
                     comes from the template's band_color filter)
           ranking   players ordered by a fit score you define — e.g. mean
                     percentile over the position's pizza set. Document the formula.
           overlay   SVG string of comparison_pizza (via plotting.fig_to_svg)
  [ ] 3. comparison_pizza(profiles, cfg) — overlay up to 5 players on one
         radar/pizza (mplsoccer Radar handles 2 well; for 3-5 consider small
         multiples instead). Your call — note the trade-off in the README.
  [ ] 4. Render shortlist.html.j2 with layout.render_html(..., template="shortlist.html.j2"),
         print it with pdf.html_to_pdf, then pdf.merge_pdfs([comparison, *reports]).
  [ ] 5. Only compare like with like: warn if the shortlist mixes position groups,
         since percentiles from different peer groups aren't comparable.

HINTS
  - Percentile computation per peer group is the slow part and five players in
    the same position share one peer group. functools.lru_cache on a helper
    keyed by (position_group, season, tier) is enough. Measure before/after.

DONE WHEN
  One command turns a 5-row CSV into one merged PDF: comparison page + 5 reports.

DOCS
  mplsoccer Radar (comparison overlays): https://mplsoccer.readthedocs.io/
  pypdf merging: https://pypdf.readthedocs.io/
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from matplotlib.figure import Figure

from core.config import Config
from core.models import PlayerProfile
from data.sources import DataSource


@dataclass(frozen=True)
class ShortlistEntry:
    player: str | None = None
    player_id: str | None = None
    season: str | None = None


def read_shortlist(path: str | Path) -> list[ShortlistEntry]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Shortlist not found: {path}")
    entries = []
    with path.open(newline="", encoding="utf-8-sig") as f:
        for i, row in enumerate(csv.DictReader(f), start=2):
            row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            entry = ShortlistEntry(row.get("player") or None, row.get("player_id") or None,
                                   row.get("season") or None)
            if not entry.player and not entry.player_id:
                raise ValueError(f"{path.name} line {i}: needs a 'player' or 'player_id' value")
            entries.append(entry)
    return entries


def comparison_pizza(profiles: list[PlayerProfile], cfg: Config) -> Figure:
    # TODO(phase 08): step 3
    raise NotImplementedError("TODO(phase 08): report/batch.py::comparison_pizza")


def build_comparison(profiles: list[PlayerProfile], cfg: Config) -> dict:
    # TODO(phase 08): step 2
    raise NotImplementedError("TODO(phase 08): report/batch.py::build_comparison")


def generate_shortlist(
    path: str | Path,
    *,
    source: DataSource,
    cfg: Config,
    season: str | None = None,
    out_dir: Path | None = None,
) -> Path:
    """Shortlist CSV -> one merged PDF. Returns the PDF path."""
    entries = read_shortlist(path)  # noqa: F841
    # TODO(phase 08): steps 1, 4, 5
    raise NotImplementedError("TODO(phase 08): report/batch.py::generate_shortlist")
