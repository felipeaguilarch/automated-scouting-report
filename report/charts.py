"""
Report charts.                                             PHASE 06 · YOU BUILD THIS
=================================================================================

WHAT THIS DOES
  Each function takes a PlayerProfile and returns a matplotlib Figure sized for
  its slot in the report — or None when the data genuinely doesn't exist (e.g.
  no tracking coverage), in which case the section is omitted from the PDF.

  The pipeline handles everything after you return the figure: SVG conversion,
  embedding, closing. Don't call plt.show() or savefig() in here.

  availability_strip() is IMPLEMENTED as a worked example of the conventions.
  Read it first, then build the rest.

CONVENTIONS (from the example)
  - Size: fig, ax = new_figure("pizza") — sizes come from plotting.SIZES_MM,
    which match the boxes in report.css.
  - Colour: band colours via core.bands.band_color(pct, cfg.bands) so a bar's
    colour always agrees with the adjective the text engine uses. Other colours
    from the palette constants in report/plotting.py.
  - Return None for "no data", raise for bugs.

TODO — in order of importance (page 1 first)
  [ ] 1. pizza_chart — mplsoccer.PyPizza, the metrics in
         cfg.pizza_sets[bio.position_group], slice values = percentiles,
         labels = MetricDef.short, slices coloured by metric group.
         Show the percentile number on each slice.
  [ ] 2. percentile_bars — horizontal bars (ax.barh) for the in_bars metrics,
         grouped by metric group, sorted within group, at most
         cfg.report.max_bars rows. Band-coloured. Reference lines at 25/50/75.
         Label each bar with the raw value (formatted per unit).
  [ ] 3. action_map — mplsoccer Pitch(pitch_type="statsbomb"), touch heatmap
         (bin_statistic + heatmap) with progressive passes/carries as arrows.
  [ ] 4. xt_zone_map — xT added summed by zone (bin_statistic with
         statistic="sum" on xt_added). Where on the pitch this player creates
         value. (Project 1 is where the real xT comes from.)
  [ ] 5. value_age_chart — scatter of profile.value_context.peers (age vs
         value, log y-axis), the player highlighted and labelled.
  [ ] 6. space_panel — small bar or dot chart of profile.space metrics, with
         "n matches covered" prominent. Return None when profile.space is None.

  Iterate fast with the preview script instead of generating whole reports:
      python scripts/preview_chart.py pizza --position CB
  It renders one chart for a fake profile and saves a PNG to output/preview/.

GOTCHAS
  - When profile.peer_group is None, percentiles are None. pizza/bars must
    still return something sensible (e.g. a "percentiles withheld" note).
  - PyPizza wants plain Python floats/ints, not numpy/None. Round percentiles.
  - The pitch maps are horizontal (120 x 80) to fit two side by side.
  - Keep titles out of the charts — the HTML box already has a label.

DOCS
  mplsoccer gallery (PyPizza, heatmaps, arrows): https://mplsoccer.readthedocs.io/
  matplotlib barh: https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.barh.html
"""

from __future__ import annotations

import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Patch

from core.bands import band_color  # noqa: F401  (you'll need it)
from core.config import Config
from core.models import PlayerProfile
from report.plotting import GRID, INK, MUTED, ACCENT_SOFT, new_figure


def pizza_chart(profile: PlayerProfile, cfg: Config) -> Figure:
    """Style profile: percentile pizza for the position's 10 key metrics."""
    # TODO(phase 06): step 1
    raise NotImplementedError("TODO(phase 06): report/charts.py::pizza_chart")


def percentile_bars(profile: PlayerProfile, cfg: Config) -> Figure:
    """Strengths & weaknesses: band-coloured percentile bars, grouped."""
    # TODO(phase 06): step 2
    raise NotImplementedError("TODO(phase 06): report/charts.py::percentile_bars")


def action_map(profile: PlayerProfile, cfg: Config) -> Figure | None:
    """Where the player touches the ball, plus progressive actions."""
    # TODO(phase 06): step 3
    raise NotImplementedError("TODO(phase 06): report/charts.py::action_map")


def xt_zone_map(profile: PlayerProfile, cfg: Config) -> Figure | None:
    """Expected threat added, summed by pitch zone."""
    # TODO(phase 06): step 4
    raise NotImplementedError("TODO(phase 06): report/charts.py::xt_zone_map")


def value_age_chart(profile: PlayerProfile, cfg: Config) -> Figure | None:
    """The player against the position's market-value / age curve."""
    # TODO(phase 06): step 5
    raise NotImplementedError("TODO(phase 06): report/charts.py::value_age_chart")


def space_panel(profile: PlayerProfile, cfg: Config) -> Figure | None:
    """Project 3 space-creation metrics, when tracking coverage exists."""
    # TODO(phase 06): step 6
    raise NotImplementedError("TODO(phase 06): report/charts.py::space_panel")


# ---------------------------------------------------------------------------
# WORKED EXAMPLE — implemented. Use it as the reference for conventions.
# ---------------------------------------------------------------------------

def availability_strip(profile: PlayerProfile, cfg: Config) -> Figure | None:
    """Minutes per matchweek: started / came off the bench / didn't play."""
    av = profile.availability
    if av is None:                              # no data -> section omitted, not an error
        return None

    fig, ax = new_figure("availability")        # exact slot size from SIZES_MM
    m = av.matches.sort_values("matchweek")
    played = m["minutes"].to_numpy() > 0
    started = m["started"].to_numpy()

    colors = np.where(started, INK, np.where(played, ACCENT_SOFT, GRID))
    heights = np.where(played, m["minutes"], 90)  # full-height pale bar marks an absence
    ax.bar(m["matchweek"], heights, width=0.78, color=colors, linewidth=0)

    ax.set_ylim(0, 95)
    ax.set_xlim(0.3, m["matchweek"].max() + 0.7)
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.set_xticks(range(5, int(m["matchweek"].max()) + 1, 5))
    ax.tick_params(axis="x", length=0, pad=2)

    handles = [Patch(color=c, label=l) for l, c in
               (("Started", INK), ("Off the bench", ACCENT_SOFT), ("Didn't play", GRID))]
    leg = ax.legend(handles=handles, loc="lower right", bbox_to_anchor=(1, 1), ncol=3,
                    handlelength=0.9, handleheight=0.9, columnspacing=1.2, borderaxespad=0.2)
    for t in leg.get_texts():
        t.set_color(MUTED)

    fig.subplots_adjust(left=0.01, right=0.995, bottom=0.2, top=0.78)
    return fig
