"""Data contracts: the schemas Projects 1-3 promise to emit.

This file is the source of truth for the interface between the four repos.
Every table a DataSource returns is validated against these schemas, so a
wrong column or dtype fails loudly at load time — not as a silently wrong
number in a PDF.

Who produces what:
    players, player_seasons, team_seasons, appearances  base data (this repo / P2)
    metrics            base per-90 stats + P1 (xT, pressing), long format
    similarity         P2
    space_metrics      P3 (sparse: only players with tracking coverage)
    actions            P1 (event locations for pitch maps)

Coordinates in `actions` use the StatsBomb pitch: x 0-120 (own goal -> opposition
goal), y 0-80. mplsoccer's pitch_type="statsbomb" matches this directly.

(A lightweight hand-rolled validator rather than pandera: zero extra
dependencies and it works on pandas 3. Swap in pandera later if you like.)
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from pandas.api import types as pdt


class ContractError(ValueError):
    pass


@dataclass(frozen=True)
class Col:
    name: str
    kind: str                    # str | int | float | bool | date | list
    nullable: bool = False


@dataclass(frozen=True)
class Schema:
    name: str
    columns: tuple[Col, ...]
    key: tuple[str, ...]         # must be unique per row
    doc: str = ""


SCHEMAS: dict[str, Schema] = {s.name: s for s in [
    Schema("players", (
        Col("player_id", "str"),
        Col("name", "str"),
        Col("name_normalized", "str"),
        Col("short_name", "str"),
        Col("aliases", "list"),
        Col("dob", "date", nullable=True),
        Col("height_cm", "int", nullable=True),
        Col("foot", "str", nullable=True),
    ), key=("player_id",), doc="Static bio. One row per player."),

    Schema("player_seasons", (
        Col("player_id", "str"),
        Col("season", "str"),
        Col("club", "str"),
        Col("league", "str"),
        Col("league_tier", "int"),
        Col("position_group", "str"),
        Col("minutes", "int"),
        Col("contract_end", "date", nullable=True),
        Col("market_value_eur", "float", nullable=True),
    ), key=("player_id", "season"), doc="One row per player per season."),

    Schema("team_seasons", (
        Col("club", "str"),
        Col("season", "str"),
        Col("league", "str"),
        Col("possession_pct", "float"),
    ), key=("club", "season"), doc="Team context; possession drives padj metrics."),

    Schema("metrics", (
        Col("player_id", "str"),
        Col("season", "str"),
        Col("metric_key", "str"),
        Col("value", "float", nullable=True),
        Col("minutes", "int"),
    ), key=("player_id", "season", "metric_key"),
        doc="Long format. value is raw (per90 or %), minutes is the denominator used."),

    Schema("similarity", (
        Col("season", "str"),
        Col("player_id", "str"),
        Col("comp_player_id", "str"),
        Col("similarity", "float"),
        Col("rank", "int"),
    ), key=("season", "player_id", "comp_player_id"), doc="Top-N comps per player (P2)."),

    Schema("space_metrics", (
        Col("player_id", "str"),
        Col("season", "str"),
        Col("metric_key", "str"),
        Col("value", "float"),
        Col("matches_covered", "int"),
    ), key=("player_id", "season", "metric_key"), doc="Sparse tracking-derived metrics (P3)."),

    Schema("appearances", (
        Col("player_id", "str"),
        Col("season", "str"),
        Col("club", "str"),
        Col("matchweek", "int"),
        Col("minutes", "int"),
        Col("started", "bool"),
    ), key=("player_id", "season", "matchweek"),
        doc="One row per club matchweek, minutes=0 when unused/absent."),

    Schema("actions", (
        Col("player_id", "str"),
        Col("season", "str"),
        Col("type", "str"),
        Col("x", "float"),
        Col("y", "float"),
        Col("end_x", "float", nullable=True),
        Col("end_y", "float", nullable=True),
        Col("xt_added", "float", nullable=True),
    ), key=(), doc="Event locations, StatsBomb coordinates (P1)."),
]}

ACTION_TYPES = ("pass", "carry", "dribble", "shot", "tackle", "interception", "pressure")


def _kind_ok(s: pd.Series, kind: str) -> bool:
    if kind == "str":
        if pdt.is_string_dtype(s):
            return True
        return s.dtype == object and pdt.infer_dtype(s, skipna=True) in ("string", "empty")
    if kind == "int":
        return pdt.is_integer_dtype(s)
    if kind == "float":
        return pdt.is_float_dtype(s) or pdt.is_integer_dtype(s)
    if kind == "bool":
        return pdt.is_bool_dtype(s)
    if kind == "date":
        return pdt.is_datetime64_any_dtype(s)
    if kind == "list":
        return s.dtype == object and all(isinstance(v, (list, tuple, np.ndarray)) for v in s.dropna())
    raise ValueError(f"unknown kind {kind}")


def validate(
    df: pd.DataFrame,
    table: str,
    *,
    metric_keys: set[str] | None = None,
    position_groups: set[str] | None = None,
) -> pd.DataFrame:
    """Check df against SCHEMAS[table]. Returns df unchanged, or raises ContractError
    listing every problem found (not just the first)."""
    schema = SCHEMAS[table]
    problems: list[str] = []

    missing = [c.name for c in schema.columns if c.name not in df.columns]
    if missing:
        problems.append(f"missing columns {missing}")

    for col in schema.columns:
        if col.name not in df.columns:
            continue
        s = df[col.name]
        if not col.nullable and s.isna().any():
            problems.append(f"'{col.name}' has {int(s.isna().sum())} nulls but is not nullable")
        if not _kind_ok(s, col.kind):
            problems.append(f"'{col.name}' should be {col.kind}, got dtype {s.dtype}")

    if schema.key and not missing and df.duplicated(list(schema.key)).any():
        n = int(df.duplicated(list(schema.key)).sum())
        problems.append(f"{n} duplicate rows on key {schema.key}")

    if metric_keys is not None and "metric_key" in df.columns:
        unknown = set(df["metric_key"].unique()) - metric_keys
        if unknown:
            problems.append(f"metric_key values not in config/metrics.yaml: {sorted(unknown)[:10]}")

    if position_groups is not None and "position_group" in df.columns:
        unknown = set(df["position_group"].unique()) - position_groups
        if unknown:
            problems.append(f"position_group values not in config/peer_groups.yaml: {sorted(unknown)}")

    if table == "actions" and not missing and len(df):
        if not df["x"].between(0, 120).all() or not df["y"].between(0, 80).all():
            problems.append("x/y outside StatsBomb pitch (x 0-120, y 0-80)")
        bad_types = set(df["type"].unique()) - set(ACTION_TYPES)
        if bad_types:
            problems.append(f"unknown action types {sorted(bad_types)}; expected {ACTION_TYPES}")

    if problems:
        raise ContractError(f"Table '{table}' violates its contract:\n  - " + "\n  - ".join(problems))
    return df


def empty_frame(table: str) -> pd.DataFrame:
    """A zero-row frame with the right columns — for optional tables that don't exist yet."""
    dtypes = {"str": "object", "int": "int64", "float": "float64", "bool": "bool",
              "date": "datetime64[ns]", "list": "object"}
    return pd.DataFrame({c.name: pd.Series(dtype=dtypes[c.kind]) for c in SCHEMAS[table].columns})
