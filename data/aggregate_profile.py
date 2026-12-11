"""Assemble everything a report needs for one player-season.

`build_profile()` gathers bio, percentiles, comparables, availability, market
value context, tracking metrics and event locations into one immutable
PlayerProfile (core/models.py). Every chart and the text engine read that
profile and nothing else, so swapping mock data for real Project 1-3 output
only touches `data/`, never `report/`.

Optional sections are None when their data is missing (no market value, no
tracking coverage, no event data); the report then leaves them out instead
of failing.

Ages are always taken on 1 Jan of the season (`season_reference_date`), for
the player, his comparables and his value peers alike.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from core.config import Config
from core.models import (
    Availability,
    Comparable,
    MetricResult,
    PlayerBio,
    PlayerProfile,
    SpaceProfile,
    ValueContext,
)
from data.sources import DataSource
from report.percentiles import compute_player_percentiles


def build_profile(player_id: str, season: str, source: DataSource, cfg: Config) -> PlayerProfile:
    """Everything a report needs for one player-season, in one immutable object."""
    bio = build_bio(player_id, season, source)
    metrics, peer_group = compute_player_percentiles(player_id, season, source, cfg)

    actions = source.actions(player_id, season)
    if actions.empty:
        actions = None      # the pitch-map charts skip themselves on None

    return PlayerProfile(
        bio=bio,
        metrics=metrics,
        peer_group=peer_group,
        comparables=_build_comparables(bio, source, cfg),
        availability=_build_availability(bio, source),
        value_context=_build_value_context(bio, source),
        space=_build_space(bio, source, cfg),
        actions=actions,
    )


def build_bio(player_id: str, season: str, source: DataSource) -> PlayerBio:
    """Static and per-season facts about the player.

    Raises:
        LookupError: unknown player_id, or no data for `season`.
    """
    players = source.players()
    ps = source.player_seasons()
    p = players.loc[players["player_id"] == player_id]
    s = ps.loc[(ps["player_id"] == player_id) & (ps["season"] == season)]
    if p.empty:
        raise LookupError(f"Unknown player_id '{player_id}'")
    if s.empty:
        played = sorted(ps.loc[ps["player_id"] == player_id, "season"])
        raise LookupError(f"{p.iloc[0]['name']} has no data for {season} (available: {played or 'none'})")
    p, s = p.iloc[0], s.iloc[0]
    dob = _none_if_na(p["dob"])
    contract = _none_if_na(s["contract_end"])
    height = _none_if_na(p["height_cm"])
    value = _none_if_na(s["market_value_eur"])
    return PlayerBio(
        player_id=player_id,
        name=p["name"],
        short_name=p["short_name"],
        season=season,
        age=_age_on(dob, season_reference_date(season)),
        dob=pd.Timestamp(dob).date() if dob is not None else None,
        height_cm=int(height) if height is not None else None,
        foot=_none_if_na(p["foot"]),
        club=s["club"],
        league=s["league"],
        league_tier=int(s["league_tier"]),
        position_group=s["position_group"],
        minutes=int(s["minutes"]),
        contract_end=pd.Timestamp(contract).date() if contract is not None else None,
        market_value_eur=float(value) if value is not None else None,
    )


def season_reference_date(season: str) -> date:
    """Ages are quoted as of 1 Jan in the middle of the season ("2024-25" -> 2025-01-01)."""
    return date(int(season[:4]) + 1, 1, 1)


def _build_comparables(bio: PlayerBio, source: DataSource, cfg: Config) -> tuple[Comparable, ...]:
    """The most similar players, best first, for the "Comparable players" table.

    Similarity scores and ranks come from Project 2; this looks up the
    player's top matches and attaches name, club, league, age and value.
    A comparable with no known value is kept (shown as "–"), not dropped.
    Returns () when there's no similarity data for this player-season.
    """
    similarity = source.similarity()
    # Similarity is season-specific: the same pair scores differently each season.
    same = (similarity["season"] == bio.season) & (similarity["player_id"] == bio.player_id)
    comps = similarity.loc[same]
    comps = comps[comps["comp_player_id"] != bio.player_id]
    comps = comps.sort_values("rank").head(cfg.report.n_comparables)
    if comps.empty:
        return ()

    # Rows now describe the comparable, so make their id the join key. The
    # original player_id (the report's subject) goes first, or there would be
    # two columns with that name.
    comps = comps.drop(columns="player_id").rename(columns={"comp_player_id": "player_id"})

    seasons = source.player_seasons()[
        ["player_id", "season", "club", "league", "position_group", "market_value_eur"]
    ]
    players = source.players()[["player_id", "name", "dob"]]
    comps = (
        comps.merge(seasons, on=["player_id", "season"], how="left")
        .merge(players, on="player_id", how="left")
        .sort_values("rank")        # merges don't guarantee row order
    )

    ref = season_reference_date(bio.season)
    return tuple(
        Comparable(
            player_id=row.player_id,
            name=row.name,
            club=row.club,
            league=row.league,
            age=_age_on(row.dob, ref),
            position_group=row.position_group,
            similarity=float(row.similarity),
            market_value_eur=_float_or_none(row.market_value_eur),
        )
        for row in comps.itertuples(index=False)
    )


def _build_availability(bio: PlayerBio, source: DataSource) -> Availability | None:
    """Minutes per matchweek plus appearances, starts and longest absence.

    Returns None when there are no appearance rows for this player-season.
    """
    app = source.appearances()
    app = app.loc[(app["player_id"] == bio.player_id) & (app["season"] == bio.season)]
    if app.empty:
        return None

    matches = (
        app.sort_values("matchweek")[["matchweek", "minutes", "started"]]
        .reset_index(drop=True)
    )
    played = matches["minutes"] > 0

    # Longest run of consecutive 0-minute matchweeks. The running count of
    # games played only rises when he plays, so each run of absences shares
    # one value; the biggest group is the longest run.
    #     minutes  90  0  0 45  0  0  0 90
    #     cumsum    1  1  1  2  2  2  2  3   -> absences grouped 1:2, 2:3 -> 3
    absences = played.cumsum()[~played]
    longest_absence = int(absences.value_counts().max()) if not absences.empty else 0

    return Availability(
        season=bio.season,
        matches=matches,
        appearances=int(played.sum()),
        starts=int(matches["started"].sum()),
        minutes=int(matches["minutes"].sum()),
        longest_absence=longest_absence,
    )


def _build_value_context(bio: PlayerBio, source: DataSource) -> ValueContext | None:
    """Age and market value of every same-position player that season.

    Feeds the value-vs-age scatter chart, where this player is highlighted
    against his peers. Returns None when he has no market value.
    """
    if bio.market_value_eur is None:
        return None

    ps = source.player_seasons()
    same_group = (
        (ps["season"] == bio.season)
        & (ps["position_group"] == bio.position_group)
        & ps["market_value_eur"].notna()
    )
    peers = ps.loc[same_group, ["player_id", "market_value_eur"]]
    peers = peers.merge(source.players()[["player_id", "dob"]], on="player_id", how="left")

    ref = season_reference_date(bio.season)
    peers["age"] = peers["dob"].map(lambda dob: _age_on(dob, ref))
    peers = peers.dropna(subset=["age"])        # no birth date, no position on the age axis
    peers["age"] = peers["age"].astype(int)

    return ValueContext(
        peers=peers[["player_id", "age", "market_value_eur"]].reset_index(drop=True),
        player_age=bio.age,
        player_value=bio.market_value_eur,
    )


def _build_space(bio: PlayerBio, source: DataSource, cfg: Config) -> SpaceProfile | None:
    """Project 3's tracking metrics for this player-season, if there are any.

    Tracking covers few players and matches, so None is the normal result.
    Values are shown raw: too few players are covered to rank them fairly.
    """
    space = source.space_metrics()
    mine = (space["season"] == bio.season) & (space["player_id"] == bio.player_id)
    if not mine.any():
        return None
    rows = space.loc[mine].set_index("metric_key")

    # Iterate the config, not the rows, so metrics always appear in config order.
    metrics = tuple(
        MetricResult(
            key=m.key, label=m.label, short=m.short, group=m.group, unit=m.unit,
            raw=float(rows.loc[m.key, "value"]),
            adjusted=None,
            percentile=None,
        )
        for m in cfg.metrics.values()
        if m.group == "space" and m.key in rows.index
    )
    return SpaceProfile(
        matches_covered=int(rows["matches_covered"].max()),
        metrics=metrics,
    )


def _age_on(dob, ref: date) -> int | None:
    if dob is None or pd.isna(dob):
        return None
    dob = pd.Timestamp(dob).date()
    return ref.year - dob.year - ((ref.month, ref.day) < (dob.month, dob.day))


def _none_if_na(v):
    return None if v is None or pd.isna(v) else v


def _float_or_none(v) -> float | None:
    v = _none_if_na(v)
    return float(v) if v is not None else None
