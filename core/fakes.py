"""Hand-built PlayerProfiles for developing charts and text BEFORE the data
stages (resolve, percentiles, build_profile) exist.

    from core.fakes import fake_profile
    p = fake_profile(cfg, "CB", percentiles={"aerial_win_pct": 12}, default_pct=50)

Used by tests/test_text_engine.py and scripts/preview_chart.py.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from core.config import Config
from core.models import (
    Availability,
    Comparable,
    MetricResult,
    PeerGroup,
    PlayerBio,
    PlayerProfile,
    SpaceProfile,
    ValueContext,
)
from data.mock_source import BASE, POS, generate_actions


def _raw_for(key: str, unit: str, position_group: str, pct: float) -> float:
    i = POS.index(position_group) if position_group in POS else POS.index("CM")
    base = BASE.get(key, (1.0,) * 6)[i]
    if unit == "pct":
        return float(np.clip(base + (pct - 50) / 4, 0, 100))
    return float(base * (0.4 + 1.2 * pct / 100))


def fake_profile(
    cfg: Config,
    position_group: str = "CM",
    *,
    percentiles: dict[str, float] | None = None,
    default_pct: float | None = None,
    seed: int = 0,
    with_space: bool = False,
    withheld: bool = False,
) -> PlayerProfile:
    """A complete, plausible PlayerProfile.

    Args:
        percentiles: fix specific metrics, e.g. {"pressures": 95}.
        default_pct: value for every metric not in `percentiles`
            (None = random but seeded, so the same seed gives the same profile).
        with_space: include a Project 3 SpaceProfile.
        withheld: simulate a peer group below the floor (no percentiles).
    """
    rng = np.random.default_rng(seed)
    percentiles = percentiles or {}
    season = cfg.season

    bio = PlayerBio(
        player_id=f"fake_{position_group}_{seed}", name="Alex Example", short_name="Example",
        season=season, age=24, dob=date(2000, 5, 17), height_cm=181, foot="left",
        club="Northford FC", league="ENG-1", league_tier=1, position_group=position_group,
        minutes=2650, contract_end=date(int(season[:4]) + 3, 6, 30), market_value_eur=18_500_000.0,
    )

    metrics = []
    for m in cfg.season_metrics:
        if m.key in percentiles:
            pct = float(percentiles[m.key])
        elif default_pct is not None:
            pct = float(default_pct)
        else:
            pct = float(np.round(rng.uniform(3, 99)))
        raw = round(_raw_for(m.key, m.unit, position_group, pct), 3)
        metrics.append(MetricResult(m.key, m.label, m.short, m.group, m.unit,
                                    raw=raw, adjusted=raw, percentile=None if withheld else pct))

    peer = None if withheld else PeerGroup(
        position_group=position_group, seasons=(season,), league_tiers=(1,),
        min_minutes=cfg.peer_groups.min_minutes, n=142)

    comps = tuple(
        Comparable(player_id=f"fake_comp_{i}", name=n, club=c, league="ENG-1", age=a,
                   position_group=position_group, similarity=s, market_value_eur=v)
        for i, (n, c, a, s, v) in enumerate([
            ("Jonas Lindqvist", "Ashford United", 26, .93, 22e6),
            ("Mateo Muñoz", "Kingsgate City", 23, .91, 15.5e6),
            ("Oumar Diallo", "Riverdale Rovers", 25, .89, None),
            ("Søren Østergaard", "Elmwick Athletic", 28, .87, 9e6),
            ("Rhys Brennan", "Portmoor Town", 22, .86, 6.5e6),
        ])
    )

    wk = np.arange(1, 35)
    started = rng.random(34) < .8
    mins = np.where(started, 90, np.where(rng.random(34) < .5, rng.integers(5, 30, 34), 0))
    mins[14:18] = 0                                   # a 4-week injury
    started[14:18] = False
    matches = pd.DataFrame({"matchweek": wk, "minutes": mins, "started": started})
    availability = Availability(season=season, matches=matches,
                                appearances=int((mins > 0).sum()), starts=int(started.sum()),
                                minutes=int(mins.sum()), longest_absence=4)

    ages = rng.integers(18, 35, 150)
    values = 10 ** (6.6 - .012 * (ages - 26) ** 2 + rng.normal(0, .35, 150))
    value_context = ValueContext(peers=pd.DataFrame({"age": ages, "market_value_eur": values}),
                                 player_age=bio.age, player_value=bio.market_value_eur)

    space = None
    if with_space:
        space = SpaceProfile(matches_covered=4, metrics=tuple(
            MetricResult(m.key, m.label, m.short, m.group, m.unit,
                         raw=round(_raw_for(m.key, m.unit, position_group, 60), 2),
                         adjusted=None, percentile=None)
            for m in cfg.metrics.values() if m.group == "space"))

    return PlayerProfile(
        bio=bio, metrics=tuple(metrics), peer_group=peer, comparables=comps,
        availability=availability, value_context=value_context, space=space,
        actions=generate_actions(bio.player_id, season, position_group, bio.minutes, bio.foot, seed),
    )
