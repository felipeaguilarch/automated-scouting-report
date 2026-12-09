import math

import numpy as np
import pandas as pd
import pytest

from report.percentiles import (
    compute_player_percentiles,
    possession_adjust,
    select_peer_group,
    shrink_toward_mean,
    to_percentiles,
)

VALUES = pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], dtype=float)


# --- to_percentiles ---------------------------------------------------------

def test_peer_maximum_ranks_top():
    p = to_percentiles(VALUES)
    assert p.idxmax() == 9 and p.max() >= 99
    assert p.between(0, 100).all()


def test_inversion_flips_bottom_decile_to_top():
    p = to_percentiles(VALUES, higher_is_better=False)
    assert p.idxmax() == 0 and p.iloc[0] >= 90


def test_nan_stays_nan_and_is_not_ranked():
    s = pd.Series([1.0, np.nan, 3.0])
    p = to_percentiles(s)
    assert math.isnan(p.iloc[1])
    assert p.iloc[2] > p.iloc[0]


# --- shrink_toward_mean -----------------------------------------------------

def test_shrinkage_moves_low_minute_player_more():
    values = pd.Series([10.0, 10.0] + [1.0] * 20)
    minutes = pd.Series([200, 3000] + [2000] * 20)
    adj = shrink_toward_mean(values, minutes, k=400)
    assert abs(adj[0] - 10) > abs(adj[1] - 10)
    assert adj[0] < 10 and adj[1] < 10


def test_shrinkage_k_zero_is_identity():
    minutes = pd.Series([900] * 10)
    pd.testing.assert_series_equal(shrink_toward_mean(VALUES, minutes, k=0), VALUES, check_names=False)


# --- possession_adjust ------------------------------------------------------

def test_possession_adjust_direction():
    adj = possession_adjust(pd.Series([2.0, 2.0, 2.0]), pd.Series([65.0, 50.0, 35.0]))
    assert adj[0] > adj[1] > adj[2]
    assert adj[1] == pytest.approx(2.0)


# --- select_peer_group ------------------------------------------------------

def _narrow_counts(mock, cfg):
    ps = mock.player_seasons()
    ps = ps[(ps["season"] == cfg.season) & (ps["minutes"] >= cfg.peer_groups.min_minutes)]
    return ps.groupby(["position_group", "league_tier"]).size()


def test_narrow_group_used_when_big_enough(mock, cfg):
    counts = _narrow_counts(mock, cfg)
    (pos, tier), n = next((k, v) for k, v in counts.items() if v >= cfg.peer_groups.widening.target_n)
    rows, pg = select_peer_group(mock.player_seasons(), position_group=pos, season=cfg.season,
                                 league_tier=tier, settings=cfg.peer_groups, all_seasons=mock.seasons())
    assert pg is not None and pg.widening_steps == ()
    assert pg.n == len(rows) == n and pg.league_tiers == (tier,)


def test_thin_group_widens_and_records_it(mock, cfg):
    counts = _narrow_counts(mock, cfg)
    (pos, tier), n = next((k, v) for k, v in counts.items() if v < cfg.peer_groups.widening.target_n)
    rows, pg = select_peer_group(mock.player_seasons(), position_group=pos, season=cfg.season,
                                 league_tier=tier, settings=cfg.peer_groups, all_seasons=mock.seasons())
    assert pg is not None and len(pg.widening_steps) >= 1
    assert pg.league_tiers is None and pg.n > n


def test_refuses_below_floor(cfg):
    tiny = pd.DataFrame({
        "player_id": [f"p{i}" for i in range(10)], "season": "2024-25", "club": "X", "league": "L",
        "league_tier": 1, "position_group": "CB", "minutes": 2000,
        "contract_end": pd.NaT, "market_value_eur": np.nan,
    })
    rows, pg = select_peer_group(tiny, position_group="CB", season="2024-25", league_tier=1,
                                 settings=cfg.peer_groups, all_seasons=["2024-25"])
    assert pg is None and rows.empty


# --- compute_player_percentiles --------------------------------------------

def _player(mock, cfg, lo, hi):
    ps = mock.player_seasons()
    return ps[(ps["season"] == cfg.season) & ps["minutes"].between(lo, hi)].iloc[0]["player_id"]


def test_regular_player_gets_every_metric(mock, cfg):
    results, pg = compute_player_percentiles(_player(mock, cfg, 2000, 4000), cfg.season, mock, cfg)
    assert pg is not None and pg.n >= cfg.peer_groups.widening.floor
    assert [r.key for r in results] == [m.key for m in cfg.season_metrics]
    pcts = [r.percentile for r in results if r.percentile is not None]
    assert len(pcts) >= len(results) - 2 and all(0 <= p <= 100 for p in pcts)


def test_low_minute_player_is_still_ranked(mock, cfg):
    results, pg = compute_player_percentiles(_player(mock, cfg, 300, 800), cfg.season, mock, cfg)
    assert any(r.percentile is not None for r in results)
