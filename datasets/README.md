# datasets/

Data files live here and are git-ignored (large, and regenerable). Only this
README is tracked.

`mock/` is created by `python scripts/make_mock_data.py`. Real data from
Projects 1–3 goes in its own folder (e.g. `real/`); point
`source.parquet_dir` in `config/settings.yaml` at it.

## Expected files

Schemas are defined in [`data/contracts.py`](../data/contracts.py), which is the
source of truth. This table is a summary.

| File | Produced by | Key | Notes |
|---|---|---|---|
| `players.parquet` | base data | player_id | Static bio, aliases list |
| `player_seasons.parquet` | base data | player_id, season | Club, position group, minutes, value, contract |
| `team_seasons.parquet` | base data | club, season | `possession_pct` drives possession adjustment |
| `appearances.parquet` | base data | player_id, season, matchweek | Every club matchweek, `minutes = 0` when absent |
| `metrics.parquet` | base + **P1** | player_id, season, metric_key | Long format; keys must exist in `config/metrics.yaml` |
| `similarity.parquet` | **P2** | season, player_id, comp_player_id | Top-N comps with rank |
| `space_metrics.parquet` | **P3** (optional) | player_id, season, metric_key | Sparse; `matches_covered` shown on the report |
| `actions.parquet` | **P1** (optional) | none | Event locations, StatsBomb coordinates (120 × 80) |
