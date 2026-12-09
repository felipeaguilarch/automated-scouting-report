# Scouting Report Generator

Player name in, two-page tactical scouting report PDF out. Project 4 of 4: the
capstone that turns the outputs of **xT** (Project 1), **recruitment & player
similarity** (Project 2) and **pitch control** (Project 3) into the document
recruitment staff actually use.

> **Status: scaffold.** Plumbing, config, mock data and tests are in place. The
> analytical core is stubbed with guided TODOs, ready to be built.
>
> TODO(phase 09): rewrite this README for a recruitment department: what the
> tool does, why it's useful, an example report image near the top, then how
> it works. Keep this build guide as `docs/BUILDING.md`.

---

## Quick start

```bash
pip install -r requirements.txt       # most of it is probably already installed
python generate_report.py --random 1  # a report for a random mock player
pytest                                # 49 pass, 34 skip = your to-do list
```

PDFs are printed with the Edge or Chrome already on your machine. Nothing extra
to install.

```bash
python generate_report.py "Lucas Silva"                 # fuzzy name lookup (after phase 03)
python generate_report.py --player-id mock_00042        # skip name lookup
python generate_report.py --random 5 --png              # 5 reports + page-1 PNG previews
python generate_report.py --player-id mock_00042 --no-pdf   # HTML only, for fast layout work
python generate_report.py --shortlist examples/shortlist_mock.csv   # after phase 08
python scripts/preview_chart.py pizza --position CB     # one chart, fake data, PNG
python scripts/make_mock_data.py                        # mock data -> Parquet
python generate_report.py --source parquet --random 1   # ...and read it back
```

## How the scaffold works

**You get a real PDF from day one.** Every stub raises `NotImplementedError`.
The pipeline catches exactly that, renders a labelled *NOT BUILT YET*
placeholder naming the function to write, and finishes the run with a list of
what's still pending. As you implement each stub, its section fills in. Any
*other* exception still crashes, so real bugs are never hidden behind a
placeholder.

**Tests switch themselves on.** Tests for the stubs are already written. While a
stub raises `NotImplementedError` its tests report as *skipped* with the TODO
in the reason. The moment you implement it, they run for real. `pytest -ra`
prints the skip list.

**Mock data stands in for Projects 1–3.** `data/mock_source.py` generates 1,500
fictional players across 5 leagues and 2 seasons, with correlated metrics,
realistic per-90 noise at low minutes, possession bias in defensive stats,
accented and duplicate names, missing values, and sparse tracking coverage.
Every report built on it is watermarked **MOCK DATA**.

## Build order

Each stub file opens with a TODO checklist, hints, gotchas and docs links.

| Phase | File | What | Done when |
|---|---|---|---|
| 01 | `report/templates/` | Redesign the baseline layout until you'd show it to a director | You'd print it |
| 03 | `data/resolve.py` | Name → player_id: accents, aliases, fuzzy match, ambiguity | `pytest tests/test_resolve.py` |
| 04 | `report/percentiles.py` | Peer groups, widening, shrinkage, possession adjustment, ranks | `pytest tests/test_percentiles.py` |
| 05 | `data/aggregate_profile.py` | One function → one `PlayerProfile` | `pytest tests/test_aggregate_profile.py` |
| 06 | `report/charts.py` | Pizza, percentile bars, pitch maps, value curve (one worked example included) | `scripts/preview_chart.py all` |
| 06 | `report/text_engine.py` + `config/text_rules.yaml` | Rule-based summary text; grow 5 example rules to ~30 | `pytest tests/test_text_engine.py` |
| 07 | `config/settings.yaml` | Point `source` at real P1/P2 Parquet; only `data/` should change | A real player's report |
| 08 | `report/batch.py` | Shortlist → comparison page + merged PDF | One command, one PDF |
| 09 | `README.md`, `examples/` | Three real-player case studies, recruitment-facing README | A reviewer gets it in 10 s |

Phase 02 (contracts and mock source) is done. You can build phases 03–06 in any
order, because charts and text can be developed against `core/fakes.py` before
the data stages exist.

## Layout

```
generate_report.py            CLI entry point
config/
  settings.yaml               season, source, PDF backend, percentile bands
  metrics.yaml                THE metric registry + per-position pizza sets
  peer_groups.yaml            position buckets, minutes floor, widening thresholds
  text_rules.yaml             conditional sentence rules            ← you extend
core/
  config.py                   loads + validates config/ into typed objects
  models.py                   PlayerProfile and friends — the shared data model
  bands.py, text_utils.py     percentile bands, name normalisation, ordinals
  fakes.py                    hand-built profiles for chart/text development
data/
  contracts.py                schemas Projects 1–3 must emit (source of truth)
  sources.py                  DataSource interface + ParquetSource
  mock_source.py              realistic fake data
  resolve.py                  name → player_id                      ← you build
  aggregate_profile.py        build_profile()                       ← you build
report/
  percentiles.py              ranking engine                        ← you build
  charts.py                   report charts (1 worked example)      ← you build
  text_engine.py              summary text                          ← you build
  batch.py                    shortlists                            ← you build
  pipeline.py                 stage orchestration, placeholders
  layout.py, pdf.py, plotting.py   Jinja → HTML → PDF/PNG, chart helpers
  templates/                  report.html.j2, report.css, shortlist.html.j2
scripts/                      make_mock_data.py, preview_chart.py
tests/
```

## Data contracts

`data/contracts.py` defines the tables the report reads. The upstream projects
must write exactly these, and every table is validated on load. See
[datasets/README.md](datasets/README.md) for which project writes which file.

## Related projects

- **xT**: Project 1, expected threat and pressing metrics. *(link once published)*
- **Recruitment & player similarity**: Project 2, similarity search and value model. *(link once published)*
- **Pitch control**: Project 3, space-creation metrics from tracking data. *(link once published)*
