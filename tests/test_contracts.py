import pandas as pd
import pytest

from data.contracts import SCHEMAS, ContractError, validate
from data.mock_source import MockSource
from data.sources import ParquetSource

TABLES = ["players", "player_seasons", "team_seasons", "metrics", "similarity",
          "space_metrics", "appearances"]


@pytest.mark.parametrize("table", TABLES)
def test_mock_tables_satisfy_contract(mock, table):
    mock._validate(getattr(mock, table)(), table)


def test_mock_actions_satisfy_contract(mock):
    pid, season = mock.player_seasons().iloc[0][["player_id", "season"]]
    mock._validate(mock.actions(pid, season), "actions")


def test_missing_column_is_reported(mock):
    df = mock.team_seasons().drop(columns=["possession_pct"])
    with pytest.raises(ContractError, match="missing columns"):
        validate(df, "team_seasons")


def test_wrong_dtype_is_reported(mock):
    df = mock.team_seasons().assign(possession_pct="high")
    with pytest.raises(ContractError, match="possession_pct"):
        validate(df, "team_seasons")


def test_duplicate_key_is_reported(mock):
    df = mock.team_seasons()
    with pytest.raises(ContractError, match="duplicate"):
        validate(pd.concat([df, df.head(1)]), "team_seasons")


def test_unknown_metric_key_is_reported(mock, cfg):
    df = mock.metrics().head(5).assign(metric_key="made_up_metric")
    with pytest.raises(ContractError, match="made_up_metric"):
        validate(df, "metrics", metric_keys=set(cfg.metrics))


def test_every_schema_has_unique_column_names():
    for s in SCHEMAS.values():
        names = [c.name for c in s.columns]
        assert len(names) == len(set(names)), s.name


def test_parquet_round_trip(cfg, tmp_path):
    """Mock -> Parquet -> ParquetSource: the same path real P1/P2 output will take."""
    small = MockSource(cfg, n_players=150)
    for name, df in small.all_tables().items():
        df.to_parquet(tmp_path / f"{name}.parquet", index=False)
    pq = ParquetSource(cfg, tmp_path)
    for table in TABLES:
        assert len(getattr(pq, table)()) == len(getattr(small, table)())
    assert pq.actions("anyone", "2024-25").empty   # optional table absent -> empty, not an error
