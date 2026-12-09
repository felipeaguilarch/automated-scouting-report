"""Load and validate everything in config/ into typed, immutable objects.

Call `load_config()` once and pass the result around. Config mistakes (typo in
a metric key, unknown position group, ...) fail here with a clear message
instead of surfacing as a confusing KeyError deep inside a chart.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from core.paths import CONFIG_DIR, resolve_path

METRIC_GROUPS = ("attacking", "possession", "defending", "space")
METRIC_SOURCES = ("base", "p1_xt", "p1_pressing", "p3_space")
METRIC_UNITS = ("per90", "pct")
RULE_GROUPS = ("style", "strength", "risk", "fit")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class MetricDef:
    key: str
    label: str
    short: str
    group: str
    source: str
    unit: str
    higher_is_better: bool
    possession_adjust: bool
    in_bars: bool
    shrink_k: float
    description: str


@dataclass(frozen=True)
class Band:
    name: str
    min: float
    word: str
    color: str


@dataclass(frozen=True)
class WideningSettings:
    target_n: int
    pool_seasons_below: int
    floor: int


@dataclass(frozen=True)
class PeerGroupSettings:
    min_minutes: int
    widening: WideningSettings
    position_groups: dict[str, str]          # code -> label, in display order
    include_goalkeepers: bool
    source_position_map: dict[str, str]


@dataclass(frozen=True)
class TextRule:
    id: str
    group: str
    when: str
    priority: int
    family: str
    text: str
    positions: tuple[str, ...] | None = None


@dataclass(frozen=True)
class SourceSettings:
    kind: str
    parquet_dir: Path
    mock_seed: int
    mock_n_players: int


@dataclass(frozen=True)
class PdfSettings:
    backend: str
    browser_path: str | None
    timeout_seconds: int


@dataclass(frozen=True)
class ReportSettings:
    n_comparables: int
    max_bars: int
    text_limits: dict[str, int]


@dataclass(frozen=True)
class Config:
    season: str
    source: SourceSettings
    output_dir: Path
    pdf: PdfSettings
    report: ReportSettings
    bands: tuple[Band, ...]
    metrics: dict[str, MetricDef]
    pizza_sets: dict[str, tuple[str, ...]]
    peer_groups: PeerGroupSettings
    text_rules: tuple[TextRule, ...]

    def metric(self, key: str) -> MetricDef:
        try:
            return self.metrics[key]
        except KeyError:
            raise KeyError(f"Unknown metric '{key}'. Is it defined in config/metrics.yaml?") from None

    def position_label(self, code: str) -> str:
        return self.peer_groups.position_groups.get(code, code)

    @property
    def season_metrics(self) -> tuple[MetricDef, ...]:
        """Metrics computed over a full season (everything except sparse P3 space metrics)."""
        return tuple(m for m in self.metrics.values() if m.group != "space")


# ---------------------------------------------------------------------------

def _read_yaml(path: Path) -> dict:
    if not path.exists():
        raise ConfigError(f"Missing config file: {path}")
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _require(cond: bool, msg: str, errors: list[str]) -> None:
    if not cond:
        errors.append(msg)


@lru_cache(maxsize=4)
def load_config(config_dir: Path | str = CONFIG_DIR) -> Config:
    config_dir = Path(config_dir)
    settings = _read_yaml(config_dir / "settings.yaml")
    metrics_raw = _read_yaml(config_dir / "metrics.yaml")
    peers_raw = _read_yaml(config_dir / "peer_groups.yaml")
    rules_raw = _read_yaml(config_dir / "text_rules.yaml")

    errors: list[str] = []

    # --- metrics -----------------------------------------------------------
    metrics: dict[str, MetricDef] = {}
    for key, m in (metrics_raw.get("metrics") or {}).items():
        try:
            md = MetricDef(
                key=key,
                label=m["label"],
                short=m.get("short", m["label"]),
                group=m["group"],
                source=m["source"],
                unit=m["unit"],
                higher_is_better=bool(m["higher_is_better"]),
                possession_adjust=bool(m.get("possession_adjust", False)),
                in_bars=bool(m.get("in_bars", True)),
                shrink_k=float(m.get("shrink_k", 0)),
                description=m.get("description", ""),
            )
        except KeyError as e:
            errors.append(f"metrics.yaml: '{key}' is missing field {e}")
            continue
        _require(md.group in METRIC_GROUPS, f"metrics.yaml: '{key}' has unknown group '{md.group}'", errors)
        _require(md.source in METRIC_SOURCES, f"metrics.yaml: '{key}' has unknown source '{md.source}'", errors)
        _require(md.unit in METRIC_UNITS, f"metrics.yaml: '{key}' has unknown unit '{md.unit}'", errors)
        metrics[key] = md

    # --- peer groups -------------------------------------------------------
    w = peers_raw.get("widening", {})
    position_groups = {code: v.get("label", code) for code, v in (peers_raw.get("position_groups") or {}).items()}
    peer_groups = PeerGroupSettings(
        min_minutes=int(peers_raw.get("min_minutes", 900)),
        widening=WideningSettings(
            target_n=int(w.get("target_n", 100)),
            pool_seasons_below=int(w.get("pool_seasons_below", 50)),
            floor=int(w.get("floor", 30)),
        ),
        position_groups=position_groups,
        include_goalkeepers=bool(peers_raw.get("include_goalkeepers", False)),
        source_position_map=dict(peers_raw.get("source_position_map") or {}),
    )
    for raw_label, code in peer_groups.source_position_map.items():
        _require(code in position_groups, f"peer_groups.yaml: '{raw_label}' maps to unknown group '{code}'", errors)

    # --- pizza sets --------------------------------------------------------
    pizza_sets: dict[str, tuple[str, ...]] = {}
    for code, keys in (metrics_raw.get("pizza_sets") or {}).items():
        _require(code in position_groups, f"metrics.yaml pizza_sets: unknown position group '{code}'", errors)
        for k in keys:
            _require(k in metrics, f"metrics.yaml pizza_sets[{code}]: unknown metric '{k}'", errors)
        pizza_sets[code] = tuple(keys)

    # --- bands -------------------------------------------------------------
    bands = tuple(Band(b["name"], float(b["min"]), b["word"], b["color"]) for b in settings.get("bands", []))
    _require(len(bands) > 0, "settings.yaml: no bands defined", errors)
    _require(list(bands) == sorted(bands, key=lambda b: -b.min), "settings.yaml: bands must be ordered highest min first", errors)
    _require(bool(bands) and bands[-1].min == 0, "settings.yaml: the last band must have min: 0", errors)

    # --- text rules --------------------------------------------------------
    rules: list[TextRule] = []
    seen_ids: set[str] = set()
    for r in rules_raw.get("rules") or []:
        try:
            rule = TextRule(
                id=r["id"],
                group=r["group"],
                when=str(r["when"]),
                priority=int(r.get("priority", 1)),
                family=r.get("family", r["id"]),
                text=" ".join(str(r["text"]).split()),
                positions=tuple(r["positions"]) if r.get("positions") else None,
            )
        except KeyError as e:
            errors.append(f"text_rules.yaml: rule {r.get('id', '?')} is missing field {e}")
            continue
        _require(rule.id not in seen_ids, f"text_rules.yaml: duplicate rule id '{rule.id}'", errors)
        _require(rule.group in RULE_GROUPS, f"text_rules.yaml: '{rule.id}' has unknown group '{rule.group}'", errors)
        for p in rule.positions or ():
            _require(p in position_groups, f"text_rules.yaml: '{rule.id}' lists unknown position '{p}'", errors)
        seen_ids.add(rule.id)
        rules.append(rule)

    # --- settings ----------------------------------------------------------
    src = settings.get("source", {})
    mock = src.get("mock", {})
    pdf = settings.get("pdf", {})
    rep = settings.get("report", {})
    _require(src.get("kind") in ("mock", "parquet"), "settings.yaml: source.kind must be 'mock' or 'parquet'", errors)
    _require(pdf.get("backend", "auto") in ("auto", "playwright", "browser"),
             "settings.yaml: pdf.backend must be auto | playwright | browser", errors)

    if errors:
        raise ConfigError("Invalid configuration:\n  - " + "\n  - ".join(errors))

    return Config(
        season=str(settings.get("season")),
        source=SourceSettings(
            kind=src["kind"],
            parquet_dir=resolve_path(src.get("parquet_dir", "datasets/mock")),
            mock_seed=int(mock.get("seed", 7)),
            mock_n_players=int(mock.get("n_players", 1500)),
        ),
        output_dir=resolve_path(settings.get("output_dir", "output")),
        pdf=PdfSettings(
            backend=pdf.get("backend", "auto"),
            browser_path=pdf.get("browser_path"),
            timeout_seconds=int(pdf.get("timeout_seconds", 60)),
        ),
        report=ReportSettings(
            n_comparables=int(rep.get("n_comparables", 5)),
            max_bars=int(rep.get("max_bars", 18)),
            text_limits={k: int(v) for k, v in (rep.get("text_limits") or {}).items()},
        ),
        bands=bands,
        metrics=metrics,
        pizza_sets=pizza_sets,
        peer_groups=peer_groups,
        text_rules=tuple(rules),
    )
