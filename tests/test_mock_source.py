import pandas as pd

from data.mock_source import MockSource


def test_deterministic(cfg):
    a, b = MockSource(cfg, seed=3, n_players=120), MockSource(cfg, seed=3, n_players=120)
    pd.testing.assert_frame_equal(a.metrics(), b.metrics())


def test_metric_keys_match_registry(mock, cfg):
    assert set(mock.metrics()["metric_key"]) == {m.key for m in cfg.season_metrics}


def test_appearance_minutes_add_up(mock):
    summed = mock.appearances().groupby(["player_id", "season"])["minutes"].sum()
    season = mock.player_seasons().set_index(["player_id", "season"])["minutes"]
    pd.testing.assert_series_equal(summed.sort_index(), season.sort_index(), check_names=False)


def test_realistic_mess_is_present(mock):
    players, ps = mock.players(), mock.player_seasons()
    assert players["name"].duplicated().any(), "need duplicate names to test disambiguation"
    assert (players["name"].str.lower() != players["name_normalized"]).any(), "need accented names"
    assert ps["market_value_eur"].isna().any(), "need missing values"
    assert (ps["minutes"] < 900).any() and (ps["minutes"] > 2500).any()


def test_similarity_excludes_self_and_is_ranked(mock):
    sim = mock.similarity()
    assert (sim["player_id"] != sim["comp_player_id"]).all()
    first = sim[sim["rank"] == 1].set_index(["season", "player_id"])["similarity"]
    second = sim[sim["rank"] == 2].set_index(["season", "player_id"])["similarity"]
    assert (first.loc[second.index] >= second).all()
