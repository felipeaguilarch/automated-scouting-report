"""
Unified player profile.                                    PHASE 05 · YOU BUILD THIS
=================================================================================

WHAT THIS DOES
  One function, one object: build_profile() gathers everything a report needs
  for one player-season into a PlayerProfile (core/models.py). Every report
  module takes that profile and nothing else — that's the seam that lets you
  swap mock data for real Project 1-3 output without touching report/.

  build_bio is done for you (it's just column plumbing). The rest is yours.

TODO
  [ ] 1. _build_comparables — top N from source.similarity() for this player and
         season (N = cfg.report.n_comparables), joined to names/clubs/values.
         Exclude the player's own club-mates? Decide, and say why in the README.
  [ ] 2. _build_availability — this player's rows from source.appearances():
         appearances (minutes > 0), starts, total minutes, longest run of
         consecutive 0-minute matchweeks. Return None if there are no rows.
  [ ] 3. _build_value_context — (age, market_value_eur) for everyone in the
         same position group and season with a known value, for the value-vs-age
         chart. Return None if the player has no value.
  [ ] 4. _build_space — this player's P3 rows from source.space_metrics() as
         MetricResults (percentile None is fine: coverage is too thin to rank).
         Return None when there are no rows — most players have none.
  [ ] 5. build_profile — call compute_player_percentiles (phase 04), the helpers
         above, and source.actions(); assemble the PlayerProfile.

HINTS
  - Use tuples, not lists, in the profile — it's frozen; keep it immutable.
  - The longest-absence calculation is a nice little run-length problem:
    groupby on (minutes > 0).cumsum() is one neat way.
  - Ages: core.models.PlayerBio.age is already computed for the player; for
    comparables and value peers, reuse _age_on() below.

GOTCHAS
  - Similarity is directional and season-specific: filter on BOTH player_id
    and season.
  - A comparable may have no market value — keep them, show "–" in the table.
  - Missing P3 data is normal, not an error. None, not an empty SpaceProfile.

DONE WHEN
  `pytest tests/test_aggregate_profile.py` passes with no skips, and
  `python generate_report.py --random 1` fills the identity band and footer.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from core.config import Config
from core.models import (
    Availability,
    Comparable,
    PeerGroup,
    PlayerBio,
    PlayerProfile,
    SpaceProfile,
    ValueContext,
)
from data.sources import DataSource
from report.percentiles import compute_player_percentiles  # noqa: F401  (you'll need it)


def season_reference_date(season: str) -> date:
    """Ages are quoted as of 1 Jan in the middle of the season ("2024-25" -> 2025-01-01)."""
    return date(int(season[:4]) + 1, 1, 1)


def _age_on(dob, ref: date) -> int | None:
    if dob is None or pd.isna(dob):
        return None
    dob = pd.Timestamp(dob).date()
    return ref.year - dob.year - ((ref.month, ref.day) < (dob.month, dob.day))


def _none_if_na(v):
    return None if v is None or pd.isna(v) else v


def build_bio(player_id: str, season: str, source: DataSource) -> PlayerBio:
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


def _build_comparables(bio: PlayerBio, source: DataSource, cfg: Config) -> tuple[Comparable, ...]:
    # TODO(phase 05): step 1
    raise NotImplementedError("TODO(phase 05): data/aggregate_profile.py::_build_comparables")


def _build_availability(bio: PlayerBio, source: DataSource) -> Availability | None:
    # TODO(phase 05): step 2
    raise NotImplementedError("TODO(phase 05): data/aggregate_profile.py::_build_availability")


def _build_value_context(bio: PlayerBio, source: DataSource) -> ValueContext | None:
    # TODO(phase 05): step 3
    raise NotImplementedError("TODO(phase 05): data/aggregate_profile.py::_build_value_context")


def _build_space(bio: PlayerBio, source: DataSource, cfg: Config) -> SpaceProfile | None:
    # TODO(phase 05): step 4
    raise NotImplementedError("TODO(phase 05): data/aggregate_profile.py::_build_space")


def build_profile(player_id: str, season: str, source: DataSource, cfg: Config) -> PlayerProfile:
    """Everything a report needs for one player-season, in one immutable object."""
    bio = build_bio(player_id, season, source)
    # TODO(phase 05): step 5 — percentiles, comparables, availability, value, space, actions.
    raise NotImplementedError("TODO(phase 05): data/aggregate_profile.py::build_profile")
