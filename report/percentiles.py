"""Percentile ranking engine.

Every "89th percentile" in the report comes from here, and every one has to
answer the question "compared to whom?". For one player-season:

    1. Peer group: same position x league tier x season, at least
       `min_minutes` played. If that's too small, widen in order (drop the
       league-tier filter, then pool the previous season) and record each
       step for the report footer. Below `floor` players, refuse to rank.
    2. For each metric, across the whole peer group:
         possession-adjust (defensive volume metrics only)
         -> shrink toward the peer mean (Empirical Bayes, by minutes)
         -> rank to 0-100, where 100 is always "good", even for metrics
            where lower is better.
    3. Read off the player's own row. A player below the minutes threshold
       is still ranked against the group, but not counted in its n.

Methodology choices
    Ranking       pandas `rank(pct=True, method="average")`: tied values share
                  a percentile, and the range is (0, 100].
    Shrinkage     (x * minutes + mean * k) / (minutes + k), mean weighted by
                  minutes, k per metric in config/metrics.yaml.
    Possession    value * 50 / (100 - possession_pct): defensive actions are
                  scaled to a team that has the ball 50% of the time. This is
                  one convention of several (others adjust per opponent pass
                  or per touch).
    Pooling       When seasons are pooled, a player's other season stays in
                  the group as a separate observation.

Known limitations
    Percentage metrics (pass_completion, aerial_win_pct) are shrunk by
    minutes; shrinking by attempts would be more accurate.

Thresholds live in config/peer_groups.yaml, per-metric flags in
config/metrics.yaml.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

import numpy as np
import pandas as pd

from core.config import Config, PeerGroupSettings
from core.models import MetricResult, PeerGroup
from data.sources import DataSource

log = logging.getLogger(__name__)

RANKED_COLUMNS = ["player_id", "season", "metric_key", "value", "adjusted", "percentile"]


def to_percentiles(values: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """Rank values on a 0-100 scale within the Series. 100 = best.

    NaN values stay NaN and are excluded from the ranking.
    """
    # Ranking in the metric's "good" direction (rather than 100 - p afterwards)
    # keeps both directions on the same scale: the best value is always 100.
    ranks = values.rank(pct=True, method="average", na_option="keep",
                        ascending=higher_is_better)
    return ranks * 100


def shrink_toward_mean(values: pd.Series, minutes: pd.Series, k: float) -> pd.Series:
    """Pull low-minute values toward the minutes-weighted mean of `values`.

    adjusted = (x * minutes + mean * k) / (minutes + k)
    k = 0 returns values unchanged.
    """
    # Weighted, so a 90-minute outlier barely moves the target that regulars
    # are shrunk toward. np.average doesn't skip NaN, so mask first.
    known = values.notna()
    mean = np.average(values[known], weights=minutes[known])
    return (values * minutes + mean * k) / (minutes + k)


def possession_adjust(values: pd.Series, possession_pct: pd.Series) -> pd.Series:
    """Adjust defensive volume for team possession (0-100).

    Increases values for players on high-possession teams and decreases them
    for low-possession teams; a 50% team is unchanged.
    """
    return values * 50 / (100 - possession_pct)


def select_peer_group(
    player_seasons: pd.DataFrame, *, position_group: str, season: str, league_tier: int,
    settings: PeerGroupSettings, all_seasons: Sequence[str],
) -> tuple[pd.DataFrame, PeerGroup | None]:
    """Pick the comparison set for a player, widening until it's big enough.

    Widening steps are recorded in PeerGroup.widening_steps as
    "dropped_league_tier" and "pooled_seasons"; the report footer prints them.

    Returns:
        (peer rows from player_seasons, PeerGroup description), or
        (empty frame, None) if even the widest group is below settings.widening.floor.
    """
    widening = settings.widening

    def peers(tiers: tuple[int, ...] | None, seasons: tuple[str, ...]) -> pd.DataFrame:
        mask = (
            (player_seasons["position_group"] == position_group)
            & (player_seasons["minutes"] >= settings.min_minutes)
            & player_seasons["season"].isin(seasons)
        )
        if tiers is not None:
            mask &= player_seasons["league_tier"].isin(tiers)
        return player_seasons[mask]

    tiers: tuple[int, ...] | None = (league_tier,)
    seasons: tuple[str, ...] = (season,)
    steps: list[str] = []
    rows = peers(tiers, seasons)

    # League tier goes first: comparing within one season matters more than
    # comparing within one league level, since tactics and form drift.
    if len(rows) < widening.target_n:
        tiers = None
        steps.append("dropped_league_tier")
        rows = peers(tiers, seasons)

    if len(rows) < widening.pool_seasons_below:
        previous = _previous_season(season, all_seasons)
        if previous is not None:
            seasons = (previous, season)
            steps.append("pooled_seasons")
            rows = peers(tiers, seasons)

    # Below the floor a percentile says more about noise than about the player.
    if len(rows) < widening.floor:
        return player_seasons.iloc[0:0], None

    return rows, PeerGroup(
        position_group=position_group,
        seasons=seasons,
        league_tiers=tiers,
        min_minutes=settings.min_minutes,
        n=len(rows),
        widening_steps=tuple(steps),
    )


def compute_player_percentiles(
    player_id: str, season: str, source: DataSource, cfg: Config,
) -> tuple[tuple[MetricResult, ...], PeerGroup | None]:
    """Every season metric for one player, ranked against their peer group.

    Returns:
        (one MetricResult per metric in cfg.season_metrics, PeerGroup or None).
        When the peer group is None, MetricResults still carry raw values but
        percentile is None; the report then says percentiles were withheld.

    Raises:
        LookupError: the player has no row for `season`.
    """
    player_seasons = source.player_seasons()
    me = player_seasons[(player_seasons["player_id"] == player_id)
                        & (player_seasons["season"] == season)]
    if me.empty:
        raise LookupError(f"{player_id} has no {season} season")
    me = me.iloc[0]

    peer_rows, peer_group = select_peer_group(
        player_seasons,
        position_group=me["position_group"],
        season=season,
        league_tier=int(me["league_tier"]),
        settings=cfg.peer_groups,
        all_seasons=source.seasons(),
    )

    if peer_group is None:
        ranked = _raw_only(player_id, season, source)
    else:
        in_group = ((peer_rows["player_id"] == player_id)
                    & (peer_rows["season"] == season)).any()
        if not in_group:
            # Below the minutes threshold: ranked against the group, but the
            # group (and its n) still means "players with enough minutes".
            log.info("%s has %d min in %s, below the %d-min peer threshold; "
                     "ranked against the group but not counted in it",
                     player_id, me["minutes"], season, cfg.peer_groups.min_minutes)
            peer_rows = pd.concat([peer_rows, me.to_frame().T], ignore_index=True)
        ranked = _rank_peer_group(peer_rows, source, cfg)

    mine = ranked[(ranked["player_id"] == player_id) & (ranked["season"] == season)]
    mine = mine.set_index("metric_key")

    results = []
    for m in cfg.season_metrics:
        row = mine.loc[m.key] if m.key in mine.index else None
        results.append(MetricResult(
            key=m.key, label=m.label, short=m.short, group=m.group, unit=m.unit,
            raw=_float_or_none(row, "value"),
            adjusted=_float_or_none(row, "adjusted"),
            percentile=_float_or_none(row, "percentile"),
        ))
    return tuple(results), peer_group


def _rank_peer_group(peer_rows: pd.DataFrame, source: DataSource, cfg: Config) -> pd.DataFrame:
    """Adjust, shrink and rank every season metric across a whole peer group.

    Returns RANKED_COLUMNS in long format. The result depends only on the peer
    group, not on which player asked, so it can be cached when batch mode
    ranks several players from the same group.
    """
    keys = peer_rows[["player_id", "season", "club"]].drop_duplicates()
    data = source.metrics().merge(keys, on=["player_id", "season"])
    data = data.merge(source.team_seasons()[["club", "season", "possession_pct"]],
                      on=["club", "season"], how="left")
    # Unknown possession means no adjustment, rather than NaN defensive values.
    data["possession_pct"] = data["possession_pct"].fillna(50.0)

    ranked = []
    for m in cfg.season_metrics:
        group = data[data["metric_key"] == m.key].copy()
        if group["value"].notna().sum() == 0:
            continue    # nobody in the group has this metric (e.g. no xT data yet)

        # Order matters: adjust, then shrink the adjusted value, then rank.
        # Ranking before shrinking would let a 300-minute fluke top the table.
        adjusted = group["value"]
        if m.possession_adjust:
            adjusted = possession_adjust(adjusted, group["possession_pct"])
        if m.shrink_k > 0:
            # metrics.minutes is the denominator each value was computed over.
            adjusted = shrink_toward_mean(adjusted, group["minutes"], m.shrink_k)

        group["adjusted"] = adjusted
        group["percentile"] = to_percentiles(adjusted, m.higher_is_better)
        ranked.append(group[RANKED_COLUMNS])

    if not ranked:
        return pd.DataFrame(columns=RANKED_COLUMNS)
    return pd.concat(ranked, ignore_index=True)


def _raw_only(player_id: str, season: str, source: DataSource) -> pd.DataFrame:
    """The player's own metric values, unranked, in the shape of _rank_peer_group."""
    metrics = source.metrics()
    mine = metrics[(metrics["player_id"] == player_id) & (metrics["season"] == season)]
    return mine[["player_id", "season", "metric_key", "value"]].assign(
        adjusted=np.nan, percentile=np.nan)


def _previous_season(season: str, all_seasons: Sequence[str]) -> str | None:
    """The season before `season` in `all_seasons`, or None if it's the earliest.

    Season strings like "2023-24" sort chronologically as plain text.
    """
    ordered = sorted(all_seasons)
    if season not in ordered:
        return None
    i = ordered.index(season)
    return ordered[i - 1] if i > 0 else None


def _float_or_none(row: pd.Series | None, column: str) -> float | None:
    """Plain float for a MetricResult, or None when missing (the report shows "–")."""
    if row is None or pd.isna(row[column]):
        return None
    return round(float(row[column]), 4)
