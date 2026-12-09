"""The data model every report module shares.

`PlayerProfile` is the single object that flows from data/ into report/.
Charts, text and layout take a profile and nothing else — no module reaches
back into a DataFrame. That is what lets you swap the data source without
touching anything in report/.

Dataclasses holding DataFrames use eq=False: comparing DataFrames with ==
is element-wise and would raise inside a generated __eq__.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date

import pandas as pd


@dataclass(frozen=True)
class PlayerBio:
    player_id: str
    name: str
    short_name: str              # for prose: usually the surname
    season: str
    age: int | None              # computed at generation time, never stored
    dob: date | None
    height_cm: int | None
    foot: str | None
    club: str
    league: str
    league_tier: int
    position_group: str
    minutes: int
    contract_end: date | None
    market_value_eur: float | None


@dataclass(frozen=True)
class PeerGroup:
    """Who the percentiles were computed against. Printed in the report footer."""
    position_group: str
    seasons: tuple[str, ...]
    league_tiers: tuple[int, ...] | None     # None = all tiers
    min_minutes: int
    n: int
    widening_steps: tuple[str, ...] = ()     # e.g. ("dropped_league_tier", "pooled_seasons")

    def describe(self, position_label: str) -> str:
        tiers = "all league tiers" if self.league_tiers is None else \
            "tier " + "/".join(str(t) for t in self.league_tiers) + " leagues"
        seasons = " + ".join(self.seasons)
        return f"{position_label} · {tiers} · {seasons} · ≥{self.min_minutes} min · n={self.n}"


@dataclass(frozen=True)
class MetricResult:
    key: str
    label: str
    short: str
    group: str
    unit: str
    raw: float | None            # value as stored (per90 or %)
    adjusted: float | None       # after possession adjustment + shrinkage
    percentile: float | None     # 0-100, direction-corrected (100 = good)


@dataclass(frozen=True)
class Comparable:
    player_id: str
    name: str
    club: str
    league: str
    age: int | None
    position_group: str
    similarity: float            # 0-1
    market_value_eur: float | None


@dataclass(frozen=True, eq=False)
class Availability:
    season: str
    matches: pd.DataFrame        # one row per club matchweek: matchweek, minutes, started
    appearances: int
    starts: int
    minutes: int
    longest_absence: int         # longest run of consecutive matchweeks with 0 minutes


@dataclass(frozen=True, eq=False)
class ValueContext:
    peers: pd.DataFrame          # age, market_value_eur for the position peer group
    player_age: int | None
    player_value: float | None


@dataclass(frozen=True)
class SpaceProfile:
    matches_covered: int
    metrics: tuple[MetricResult, ...]


class MetricView:
    """Attribute access over metric values: `profile.pct.progressive_passes`.

    Missing metrics return NaN, so `pct.x > 80` is simply False instead of
    raising — a text rule about a metric we don't have just doesn't fire.
    """

    def __init__(self, values: dict[str, float | None]):
        self._values = values

    def __getattr__(self, key: str) -> float:
        if key.startswith("_"):
            raise AttributeError(key)
        v = self._values.get(key)
        return math.nan if v is None else float(v)

    def __getitem__(self, key: str) -> float:
        return self.__getattr__(key)

    def items(self):
        return self._values.items()

    def __repr__(self) -> str:
        return f"MetricView({self._values!r})"


@dataclass(frozen=True, eq=False)
class PlayerProfile:
    bio: PlayerBio
    metrics: tuple[MetricResult, ...]
    peer_group: PeerGroup | None             # None = peer group below floor; no percentiles
    comparables: tuple[Comparable, ...] = ()
    availability: Availability | None = None
    value_context: ValueContext | None = None
    space: SpaceProfile | None = None        # None when no tracking coverage (P3)
    actions: pd.DataFrame | None = None      # event locations for pitch maps (P1)

    def metric(self, key: str) -> MetricResult | None:
        return next((m for m in self.metrics if m.key == key), None)

    @property
    def pct(self) -> MetricView:
        return MetricView({m.key: m.percentile for m in self.metrics})

    @property
    def raw(self) -> MetricView:
        return MetricView({m.key: m.raw for m in self.metrics})


@dataclass(frozen=True)
class ReportText:
    style: tuple[str, ...] = ()
    strengths: tuple[str, ...] = ()
    risks: tuple[str, ...] = ()
    fit: tuple[str, ...] = ()
    rule_ids: tuple[str, ...] = ()           # which rules produced the text — for auditing
