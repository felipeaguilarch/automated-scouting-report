import shutil

import pytest

from core.config import ConfigError, load_config
from core.paths import CONFIG_DIR


def test_config_loads(cfg):
    assert cfg.metrics and cfg.text_rules and cfg.bands
    assert cfg.season


def test_every_position_has_a_ten_metric_pizza(cfg):
    outfield = [p for p in cfg.peer_groups.position_groups if p != "GK"]
    for pos in outfield:
        keys = cfg.pizza_sets[pos]
        assert len(keys) == 10, pos
        assert all(cfg.metric(k).group != "space" for k in keys), pos


def test_bands_cover_zero_to_hundred(cfg):
    assert cfg.bands[0].min >= cfg.bands[-1].min == 0


def test_season_metrics_exclude_space(cfg):
    assert all(m.group != "space" for m in cfg.season_metrics)


def test_bad_config_fails_with_clear_message(tmp_path):
    bad = tmp_path / "config"
    shutil.copytree(CONFIG_DIR, bad)
    metrics = bad / "metrics.yaml"
    metrics.write_text(metrics.read_text(encoding="utf-8").replace("group: attacking", "group: attackng", 1),
                       encoding="utf-8")
    with pytest.raises(ConfigError, match="unknown group 'attackng'"):
        load_config(bad)
