"""Where data comes from. Everything downstream talks to a DataSource and
never knows whether it's mock data or real Parquet from Projects 1-3.

Swapping sources (phase 07) should mean changing `source.kind` in
config/settings.yaml and nothing else.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path

import pandas as pd

from core.config import Config
from data.contracts import empty_frame, validate

log = logging.getLogger(__name__)


class DataSource(ABC):
    """Read-only access to every table in data/contracts.py.

    Returned DataFrames should be treated as read-only.
    """

    name: str = "abstract"

    def __init__(self, cfg: Config):
        self.cfg = cfg

    @abstractmethod
    def players(self) -> pd.DataFrame: ...

    @abstractmethod
    def player_seasons(self) -> pd.DataFrame: ...

    @abstractmethod
    def team_seasons(self) -> pd.DataFrame: ...

    @abstractmethod
    def metrics(self) -> pd.DataFrame: ...

    @abstractmethod
    def similarity(self) -> pd.DataFrame: ...

    @abstractmethod
    def space_metrics(self) -> pd.DataFrame: ...

    @abstractmethod
    def appearances(self) -> pd.DataFrame: ...

    @abstractmethod
    def actions(self, player_id: str, season: str) -> pd.DataFrame:
        """Event locations for one player-season (can be large, so fetched per player)."""

    def seasons(self) -> list[str]:
        return sorted(self.player_seasons()["season"].unique())

    def _validate(self, df: pd.DataFrame, table: str) -> pd.DataFrame:
        return validate(
            df, table,
            metric_keys=set(self.cfg.metrics),
            position_groups=set(self.cfg.peer_groups.position_groups),
        )


class ParquetSource(DataSource):
    """Reads <dir>/<table>.parquet. Optional tables (space_metrics, actions)
    may be absent and come back empty."""

    name = "parquet"
    OPTIONAL = ("space_metrics", "actions")

    def __init__(self, cfg: Config, directory: Path | None = None):
        super().__init__(cfg)
        self.dir = Path(directory or cfg.source.parquet_dir)
        if not self.dir.exists():
            raise FileNotFoundError(
                f"Parquet directory {self.dir} not found. "
                "Run `python scripts/make_mock_data.py` to create mock Parquet files, "
                "or point source.parquet_dir at Project 1/2 output."
            )
        self._cache: dict[str, pd.DataFrame] = {}

    def _table(self, table: str) -> pd.DataFrame:
        if table not in self._cache:
            path = self.dir / f"{table}.parquet"
            if not path.exists():
                if table in self.OPTIONAL:
                    log.info("%s not found — treating as empty", path.name)
                    self._cache[table] = empty_frame(table)
                    return self._cache[table]
                raise FileNotFoundError(f"Required table missing: {path}")
            self._cache[table] = self._validate(pd.read_parquet(path), table)
        return self._cache[table]

    def players(self): return self._table("players")
    def player_seasons(self): return self._table("player_seasons")
    def team_seasons(self): return self._table("team_seasons")
    def metrics(self): return self._table("metrics")
    def similarity(self): return self._table("similarity")
    def space_metrics(self): return self._table("space_metrics")
    def appearances(self): return self._table("appearances")

    def actions(self, player_id: str, season: str) -> pd.DataFrame:
        path = self.dir / "actions.parquet"
        if not path.exists():
            return empty_frame("actions")
        df = pd.read_parquet(path, filters=[("player_id", "==", player_id), ("season", "==", season)])
        return self._validate(df, "actions")


def get_source(cfg: Config, kind: str | None = None) -> DataSource:
    kind = kind or cfg.source.kind
    if kind == "mock":
        from data.mock_source import MockSource
        return MockSource(cfg)
    if kind == "parquet":
        return ParquetSource(cfg)
    raise ValueError(f"Unknown source kind '{kind}' (expected mock | parquet)")
