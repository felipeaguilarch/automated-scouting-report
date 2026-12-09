"""Phase 05 — data/aggregate_profile.py. Skipped until build_profile is implemented
(and, transitively, the phase 04 percentile functions it calls)."""

import pytest

from data.aggregate_profile import build_profile


def _pick(mock, cfg, *, space=False, null_value=False):
    ps = mock.player_seasons()
    ps = ps[(ps["season"] == cfg.season) & (ps["minutes"] >= 1500)]
    covered = set(mock.space_metrics().query("season == @cfg.season")["player_id"])
    ps = ps[ps["player_id"].isin(covered) == space]
    ps = ps[ps["market_value_eur"].isna() == null_value]
    return ps.iloc[0]["player_id"]


@pytest.fixture(scope="module")
def profile(mock, cfg):
    return build_profile(_pick(mock, cfg), cfg.season, mock, cfg)


def test_bio_and_metrics(profile, cfg):
    assert profile.bio.season == cfg.season
    assert len(profile.metrics) == len(cfg.season_metrics)
    assert profile.peer_group is not None


def test_comparables(profile, cfg):
    comps = profile.comparables
    assert 0 < len(comps) <= cfg.report.n_comparables
    assert profile.bio.player_id not in {c.player_id for c in comps}
    sims = [c.similarity for c in comps]
    assert sims == sorted(sims, reverse=True)


def test_availability(profile):
    av = profile.availability
    assert av is not None
    assert av.minutes == profile.bio.minutes
    assert 0 <= av.starts <= av.appearances <= len(av.matches)
    assert av.longest_absence >= 0


def test_value_context(profile):
    vc = profile.value_context
    assert vc is not None and len(vc.peers) > 10
    assert {"age", "market_value_eur"} <= set(vc.peers.columns)


def test_actions_attached(profile):
    assert profile.actions is not None and len(profile.actions) > 0


def test_no_tracking_means_space_is_none(profile):
    assert profile.space is None


def test_tracked_player_has_space(mock, cfg):
    p = build_profile(_pick(mock, cfg, space=True), cfg.season, mock, cfg)
    assert p.space is not None and p.space.matches_covered >= 1 and p.space.metrics


def test_missing_market_value_is_fine(mock, cfg):
    p = build_profile(_pick(mock, cfg, null_value=True), cfg.season, mock, cfg)
    assert p.bio.market_value_eur is None
