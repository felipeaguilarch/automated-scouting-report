"""Schema-valid fake data, so the whole report pipeline can be built and tested
before Projects 1-3 exist.

Deliberately not too clean — clean mock data hides the bugs real data exposes:
  - metrics are correlated through latent player traits (quality, attacking,
    possession, defending), so pizza charts have recognisable shapes
  - per-90 values are sampled from counts over the minutes actually played,
    so low-minute players are noisy (this is what shrinkage fixes)
  - dominant teams defend less, so raw defensive volume is biased by team
    possession (this is what possession adjustment fixes)
  - accented names, duplicate full names, aliases, nulls in bio fields
  - some players only appear in one season; ~15% change club between seasons
  - only ~12% of regular players have tracking (P3) coverage

All clubs and players are fictional. Same seed -> identical data.
"""

from __future__ import annotations

import logging
import zlib

import numpy as np
import pandas as pd

from core.config import Config
from core.text_utils import normalize_name
from data.contracts import ACTION_TYPES
from data.sources import DataSource

log = logging.getLogger(__name__)

SEASONS = ("2023-24", "2024-25")
MATCHWEEKS = 34
CLUBS_PER_LEAGUE = 18
LEAGUES = (("ENG-1", 1), ("ESP-1", 1), ("GER-1", 1), ("ENG-2", 2), ("NED-1", 2))
POSITION_SHARE = {"CB": .19, "FB": .17, "DM": .10, "CM": .15, "AM": .21, "CF": .18}
POS = tuple(POSITION_SHARE)

# Median "true" value per position, in POS order: CB FB DM CM AM CF.
# Metrics added to metrics.yaml but missing here get a generic 1.0 per 90.
BASE = {
    "npxg":                  (.04, .05, .05, .09, .22, .38),
    "shots":                 (.5, .6, .7, 1.2, 2.2, 2.9),
    "touches_in_box":        (.9, 1.6, 1.0, 2.0, 4.5, 6.0),
    "xa":                    (.02, .10, .06, .12, .20, .12),
    "key_passes":            (.3, .9, .7, 1.2, 1.8, 1.1),
    "dribbles_completed":    (.2, .7, .5, .8, 1.8, 1.0),
    "shot_creating_actions": (.9, 2.0, 1.8, 2.6, 3.8, 2.9),
    "progressive_passes":    (4.5, 4.8, 6.5, 6.0, 3.8, 1.6),
    "progressive_carries":   (1.5, 2.4, 1.8, 2.4, 4.0, 1.8),
    "passes_final_third":    (3.5, 4.0, 5.5, 5.0, 2.5, 1.0),
    "pass_completion":       (86, 78, 85, 83, 75, 68),
    "dispossessed":          (.3, .9, .8, 1.1, 1.9, 1.8),
    "xt_passes":             (.03, .06, .05, .07, .09, .04),
    "xt_carries":            (.01, .03, .02, .03, .07, .04),
    "tackles_won":           (1.2, 1.4, 1.8, 1.3, .8, .4),
    "interceptions":         (1.3, 1.0, 1.4, .9, .4, .2),
    "blocks":                (1.4, 1.0, 1.2, .9, .5, .3),
    "clearances":            (4.5, 1.8, 1.3, .8, .3, .5),
    "aerial_win_pct":        (63, 48, 52, 45, 33, 42),
    "pressures":             (10, 15, 18, 19, 17, 16),
    "pressure_regains":      (1.8, 2.6, 3.4, 3.0, 2.4, 2.0),
    "space_created":         (40, 120, 60, 90, 160, 180),
    "off_ball_runs":         (8, 22, 12, 18, 28, 30),
    "dangerous_runs":        (.5, 2.0, 1.0, 2.5, 5.0, 7.0),
}
# Attempts per 90 behind each percentage metric.
ATTEMPTS = {
    "pass_completion": (55, 48, 60, 55, 38, 25),
    "aerial_win_pct":  (4.5, 2.0, 3.0, 2.0, 1.2, 5.0),
}
# Continuous metrics (xG-like) are sampled as counts of this unit size.
CONTINUOUS_UNIT = {"npxg": .05, "xa": .05, "xt_passes": .005, "xt_carries": .005}
HEIGHT = (189, 178, 183, 180, 176, 184)

# Action generation: mean x for on-ball and defensive actions (StatsBomb, 0-120).
ZONE_X = {"CB": (35, 25), "FB": (60, 35), "DM": (50, 40), "CM": (62, 50), "AM": (85, 70), "CF": (98, 80)}
# Weights in ACTION_TYPES order: pass carry dribble shot tackle interception pressure
TYPE_WEIGHTS = {
    "CB": (.55, .15, .01, .01, .06, .08, .14),
    "FB": (.42, .18, .04, .01, .08, .07, .20),
    "DM": (.48, .14, .02, .01, .09, .08, .18),
    "CM": (.45, .16, .03, .02, .07, .06, .21),
    "AM": (.35, .20, .08, .05, .05, .04, .23),
    "CF": (.30, .15, .07, .10, .04, .03, .31),
}

FIRST_NAMES = [
    "Nicolò", "João", "Søren", "Ángel", "José", "Luka", "Mateo", "Lucas", "Youssef", "Kai",
    "Ibrahima", "Thiago", "Rúben", "Pedro", "Marco", "Jonas", "Emil", "Arda", "Oumar", "Dani",
    "Iker", "Tomás", "Matías", "Kenji", "Bruno", "Hugo", "Mats", "Lennart", "Jérémie", "Aurélien",
    "Moussa", "Cheikh", "Rasmus", "Kacper", "Dušan", "Milan", "Ole", "Bastian", "Florian", "Théo",
    "Rayan", "Sandro", "Fabián", "Joško", "N'Golo", "Eoin", "Callum", "Rhys", "Kieran", "Liam",
    "Diego", "Álvaro", "Gonçalo", "Wojciech", "Björn", "Çağlar", "Mikel", "Sergio", "Enzo", "Amadou",
]
LAST_NAMES = [
    "Østergaard", "Muñoz", "Kowalski", "Mbaye", "van der Berg", "O'Neill", "Silva", "Santos",
    "Novák", "Petrović", "Schäfer", "Lefèvre", "Diallo", "Okafor", "García", "Martínez", "Rossi",
    "Bianchi", "Jansen", "de Jong", "Fischer", "Larsen", "Andersen", "Yılmaz", "Kaya", "Nakamura",
    "Takahashi", "Moreno", "Herrera", "Costa", "Ferreira", "Dubois", "Fontaine", "Traoré", "Koné",
    "Hughes", "Walsh", "Murphy", "Horvat", "Jovanović", "Nielsen", "Lindqvist", "Bergström",
    "Wójcik", "Brennan", "MacLeod", "Ahmadi", "El Idrissi", "Ben Ali", "N'Diaye", "Sarr",
    "Benítez", "Vidal", "Castro", "Romero", "Gómez", "Pereira", "Almeida", "Rodrigues", "Lopes",
    "Meyer", "Wagner", "Becker", "Hoffmann", "Krüger", "Šimić", "Kovač", "Popescu", "Ionescu",
    "Papadopoulos", "Öztürk", "Çelik", "Dahl", "Holm", "Saint-Pierre", "Mendy", "Camara", "Touré",
    "Owusu", "Mensah",
]
_TOWN_A = ["North", "South", "East", "West", "Port", "Kings", "Lake", "Mill", "Ash", "Elm", "Oak",
           "Stone", "River", "Glen", "High", "Fair", "Red", "Black", "Iron", "Silver"]
_TOWN_B = ["field", "haven", "ford", "bury", "ton", "wick", "mouth", "dale", "gate", "moor", "bourne", "stead"]
_CLUB_SUFFIX = ["FC", "United", "City", "Athletic", "Rovers", "Albion", "Town", "Wanderers"]


# ---------------------------------------------------------------------------
# Actions (module-level so core/fakes.py can reuse it)
# ---------------------------------------------------------------------------

def _threat(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Toy threat surface: rises steeply toward the opposition goal, peaks centrally."""
    return 0.25 * (x / 120) ** 4 * np.exp(-((y - 40) / 25) ** 2)


def generate_actions(player_id: str, season: str, position_group: str, minutes: int,
                     foot: str | None, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(zlib.crc32(f"{player_id}|{season}".encode()) ^ seed)
    pos = position_group if position_group in ZONE_X else "CM"
    n = max(int(minutes / 90 * 55), 0)
    types = rng.choice(ACTION_TYPES, size=n, p=TYPE_WEIGHTS[pos])
    on_ball = np.isin(types, ("pass", "carry", "dribble", "shot"))
    mx_on, mx_def = ZONE_X[pos]
    x = np.where(on_ball, rng.normal(mx_on, 16, n), rng.normal(mx_def, 16, n))
    side = {"left": 62, "right": 18}.get(foot or "right", 18) if pos in ("FB", "AM") else 40
    y = rng.normal(side, 11, n)
    is_shot = types == "shot"
    x[is_shot] = rng.normal(104, 6, is_shot.sum())
    y[is_shot] = rng.normal(40, 7, is_shot.sum())
    x, y = np.clip(x, 0.5, 119.5), np.clip(y, 0.5, 79.5)

    moves = np.isin(types, ("pass", "carry", "dribble"))
    dist = np.where(types == "pass", rng.normal(9, 11, n), rng.normal(6, 6, n))
    end_x = np.where(moves, np.clip(x + dist, 0.5, 119.5), np.nan)
    end_y = np.where(moves, np.clip(y + rng.normal(0, 10, n), 0.5, 79.5), np.nan)
    xt = np.where(np.isin(types, ("pass", "carry")), _threat(end_x, end_y) - _threat(x, y), np.nan)

    return pd.DataFrame({
        "player_id": player_id, "season": season, "type": types,
        "x": x.round(1), "y": y.round(1),
        "end_x": end_x.round(1), "end_y": end_y.round(1), "xt_added": xt.round(4),
    })


# ---------------------------------------------------------------------------

class MockSource(DataSource):
    name = "mock"

    def __init__(self, cfg: Config, seed: int | None = None, n_players: int | None = None):
        super().__init__(cfg)
        self.seed = cfg.source.mock_seed if seed is None else seed
        self.n_players = cfg.source.mock_n_players if n_players is None else n_players
        self._t = _generate(cfg, self.seed, self.n_players)
        log.debug("MockSource: %d players, %d player-seasons", len(self._t["players"]),
                  len(self._t["player_seasons"]))

    def players(self): return self._t["players"]
    def player_seasons(self): return self._t["player_seasons"]
    def team_seasons(self): return self._t["team_seasons"]
    def metrics(self): return self._t["metrics"]
    def similarity(self): return self._t["similarity"]
    def space_metrics(self): return self._t["space_metrics"]
    def appearances(self): return self._t["appearances"]

    def actions(self, player_id: str, season: str) -> pd.DataFrame:
        ps = self.player_seasons()
        row = ps[(ps["player_id"] == player_id) & (ps["season"] == season)]
        if row.empty:
            return generate_actions(player_id, season, "CM", 0, None).iloc[0:0]
        foot = self.players().set_index("player_id").at[player_id, "foot"]
        r = row.iloc[0]
        return generate_actions(player_id, season, r["position_group"], int(r["minutes"]),
                                None if pd.isna(foot) else foot, self.seed)

    def all_tables(self) -> dict[str, pd.DataFrame]:
        return dict(self._t)


# ---------------------------------------------------------------------------

def _club_names(rng: np.random.Generator, n: int) -> list[str]:
    combos = [f"{a}{b} {s}" for a in _TOWN_A for b in _TOWN_B for s in _CLUB_SUFFIX]
    return list(rng.choice(combos, size=n, replace=False))


def _generate(cfg: Config, seed: int, n: int) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)

    # --- clubs & team seasons ---------------------------------------------
    n_clubs = len(LEAGUES) * CLUBS_PER_LEAGUE
    clubs = pd.DataFrame({
        "club": _club_names(rng, n_clubs),
        "league": np.repeat([lg for lg, _ in LEAGUES], CLUBS_PER_LEAGUE),
        "league_tier": np.repeat([t for _, t in LEAGUES], CLUBS_PER_LEAGUE),
    })
    tier1_clubs = np.flatnonzero(clubs["league_tier"].to_numpy() == 1)
    tier2_clubs = np.flatnonzero(clubs["league_tier"].to_numpy() == 2)

    poss_by_season = {}
    prev = rng.normal(50, 6, n_clubs)
    for season in SEASONS:
        poss = np.clip(0.75 * prev + 0.25 * 50 + rng.normal(0, 2.5, n_clubs), 36, 66)
        poss_by_season[season] = poss
        prev = poss
    team_seasons = pd.concat([
        pd.DataFrame({"club": clubs["club"], "season": s, "league": clubs["league"],
                      "possession_pct": poss_by_season[s].round(1)})
        for s in SEASONS
    ], ignore_index=True)

    # --- players (static) ----------------------------------------------------
    pos_idx = rng.choice(len(POS), size=n, p=list(POSITION_SHARE.values()))
    pos = np.array(POS)[pos_idx]
    first = rng.choice(FIRST_NAMES, size=n)
    last = rng.choice(LAST_NAMES, size=n)
    names = [f"{f} {l}" for f, l in zip(first, last)]
    age0 = np.clip(rng.normal(25.5, 4.2, n), 17, 36)            # age on 2023-08-01
    dob = np.datetime64("2023-08-01") - (age0 * 365.25).astype("timedelta64[D]")
    dob = pd.Series(pd.to_datetime(dob)).mask(rng.random(n) < .01)
    height = np.round(rng.normal(np.array(HEIGHT)[pos_idx], 5.5))
    foot = rng.choice(["right", "left", "both"], size=n, p=[.73, .23, .04]).astype(object)
    foot[rng.random(n) < .02] = None

    r = rng.random(n)
    aliases = [
        [f"{f[0]}. {l}"] if ri < .25 else ([f] if ri < .32 else [])
        for f, l, ri in zip(first, last, r)
    ]
    ids = [f"mock_{i:05d}" for i in range(n)]
    players = pd.DataFrame({
        "player_id": ids,
        "name": names,
        "name_normalized": [normalize_name(x) for x in names],
        "short_name": last,
        "aliases": aliases,
        "dob": dob,
        "height_cm": pd.array(np.where(rng.random(n) < .03, np.nan, height), dtype="Int64"),
        "foot": foot,
    })

    # Latent traits: quality, attacking, possession, defending
    L = rng.normal(size=(n, 4))
    factor_for_group = {"attacking": L[:, 1], "possession": L[:, 2], "defending": L[:, 3]}
    height_z = (height - np.array(HEIGHT)[pos_idx]) / 5.5

    ps_frames, app_frames, met_frames, space_frames = [], [], [], []
    club_idx_prev = None
    wk = np.arange(MATCHWEEKS)

    for s_i, season in enumerate(SEASONS):
        present = rng.random(n) > .07
        q = L[:, 0] + rng.normal(0, .2, n) + s_i * .15 * (age0 < 23)

        # Club: better players drift to tier-1 leagues; most stay put between seasons.
        tier = np.where(rng.random(n) < 1 / (1 + np.exp(-(0.3 + 1.1 * q))), 1, 2)
        new_club = np.where(tier == 1, rng.choice(tier1_clubs, n), rng.choice(tier2_clubs, n))
        club_idx = new_club if club_idx_prev is None else \
            np.where(rng.random(n) < .85, club_idx_prev, new_club)
        club_idx_prev = club_idx
        club = clubs["club"].to_numpy()[club_idx]
        league = clubs["league"].to_numpy()[club_idx]
        league_tier = clubs["league_tier"].to_numpy()[club_idx]
        poss = poss_by_season[season][club_idx]

        # Appearances: role decides start/sub probability; ~30% have one injury spell.
        role = q + rng.normal(0, .8, n)
        start_p = np.select([role > .3, role > -.6], [.86, .45], .10)
        sub_p = np.select([role > .3, role > -.6], [.55, .45], .30)
        inj_start, inj_len = rng.integers(0, MATCHWEEKS, n), rng.integers(2, 10, n)
        injured = (rng.random(n) < .3)[:, None] & (wk >= inj_start[:, None]) & \
            (wk < (inj_start + inj_len)[:, None])
        started = (rng.random((n, MATCHWEEKS)) < start_p[:, None]) & ~injured
        start_min = np.where(rng.random((n, MATCHWEEKS)) < .72, 90, rng.integers(55, 90, (n, MATCHWEEKS)))
        sub = ~started & ~injured & (rng.random((n, MATCHWEEKS)) < sub_p[:, None])
        mins = np.where(started, start_min, np.where(sub, rng.integers(3, 36, (n, MATCHWEEKS)), 0))
        total = mins.sum(axis=1)

        idx = np.flatnonzero(present)
        app_frames.append(pd.DataFrame({
            "player_id": np.repeat(np.array(ids)[idx], MATCHWEEKS),
            "season": season,
            "club": np.repeat(club[idx], MATCHWEEKS),
            "matchweek": np.tile(wk + 1, len(idx)),
            "minutes": mins[idx].ravel(),
            "started": started[idx].ravel(),
        }))

        # Player-season bio: value from quality, age curve, league tier.
        end_year = int(season[:4]) + 1
        age_s = age0 + s_i
        log_v = 6.2 + .38 * q + .35 * (league_tier == 1) + .08 * np.isin(pos, ("AM", "CF")) \
            - .012 * (age_s - 25.5) ** 2 + rng.normal(0, .18, n)
        value = np.maximum(np.round(10 ** log_v / 1e5) * 1e5, 1e5)
        value[rng.random(n) < .10] = np.nan
        contract = pd.to_datetime([f"{end_year + k}-06-30" for k in rng.integers(0, 5, n)])
        contract = pd.Series(contract).mask(rng.random(n) < .08)
        ps_frames.append(pd.DataFrame({
            "player_id": np.array(ids)[idx],
            "season": season,
            "club": club[idx],
            "league": league[idx],
            "league_tier": league_tier[idx].astype("int64"),
            "position_group": pos[idx],
            "minutes": total[idx].astype("int64"),
            "contract_end": contract.to_numpy()[idx],
            "market_value_eur": value[idx],
        }))

        # Season metrics.
        played = idx[total[idx] > 0]
        minutes_p = total[played]
        for m in cfg.season_metrics:
            base = np.array(BASE.get(m.key, (1.0,) * 6), dtype=float)[pos_idx][played]
            noise = rng.normal(0, 1, len(played))
            qp = q[played]
            if m.unit == "pct":
                factor = height_z[played] if m.key == "aerial_win_pct" else factor_for_group[m.group][played]
                logit = np.log(base / (100 - base)) + .25 * qp + .35 * factor + .15 * noise
                p = 1 / (1 + np.exp(-logit))
                rate = np.array(ATTEMPTS.get(m.key, (10,) * 6), dtype=float)[pos_idx][played]
                att = rng.poisson(rate * minutes_p / 90)
                val = np.where(att > 0, 100 * rng.binomial(att, p) / np.maximum(att, 1), np.nan)
            else:
                if m.higher_is_better:
                    true = base * np.exp(.18 * qp + .32 * factor_for_group[m.group][played] + .12 * noise)
                else:  # ball losses: attackers carry more, better players lose it less
                    true = base * np.exp(.28 * L[played, 1] - .15 * qp + .12 * noise)
                if m.possession_adjust:
                    true = true * ((100 - poss[played]) / 50) ** .8   # dominant teams defend less
                elif m.group == "attacking":
                    true = true * (poss[played] / 50) ** .5
                unit = CONTINUOUS_UNIT.get(m.key, 1.0)
                val = rng.poisson(true * minutes_p / 90 / unit) * unit * 90 / minutes_p
            met_frames.append(pd.DataFrame({
                "player_id": np.array(ids)[played], "season": season, "metric_key": m.key,
                "value": np.round(val, 4), "minutes": minutes_p.astype("int64"),
            }))

        # Sparse tracking coverage (P3).
        covered = idx[(total[idx] >= 900) & (rng.random(len(idx)) < .12)]
        mc = rng.integers(1, 7, len(covered))
        for key in (k for k, md in cfg.metrics.items() if md.group == "space"):
            base = np.array(BASE.get(key, (1.0,) * 6), dtype=float)[pos_idx][covered]
            true = base * np.exp(.3 * L[covered, 1] + .2 * rng.normal(0, 1, len(covered)))
            val = true * rng.gamma(4 * mc, 1 / (4 * mc))
            space_frames.append(pd.DataFrame({
                "player_id": np.array(ids)[covered], "season": season, "metric_key": key,
                "value": np.round(val, 2), "matches_covered": mc.astype("int64"),
            }))

    player_seasons = pd.concat(ps_frames, ignore_index=True)
    metrics = pd.concat(met_frames, ignore_index=True)
    return {
        "players": players,
        "player_seasons": player_seasons,
        "team_seasons": team_seasons,
        "metrics": metrics,
        "similarity": _similarity(cfg, metrics, player_seasons),
        "space_metrics": pd.concat(space_frames, ignore_index=True),
        "appearances": pd.concat(app_frames, ignore_index=True),
    }


def _similarity(cfg: Config, metrics: pd.DataFrame, player_seasons: pd.DataFrame,
                top_n: int = 50, min_minutes: int = 450) -> pd.DataFrame:
    """Stand-in for Project 2: cosine similarity on z-scored metrics, within
    season and position group."""
    keys = [m.key for m in cfg.season_metrics if m.in_bars]
    wide = metrics[metrics["metric_key"].isin(keys)].pivot_table(
        index=["player_id", "season"], columns="metric_key", values="value")
    wide = wide.join(player_seasons.set_index(["player_id", "season"])[["position_group", "minutes"]])
    wide = wide[wide["minutes"] >= min_minutes]

    frames = []
    for (season, _), grp in wide.groupby(["season", "position_group"]):
        X = grp[keys].to_numpy(dtype=float)
        X = (X - np.nanmean(X, axis=0)) / (np.nanstd(X, axis=0) + 1e-9)
        X = np.nan_to_num(X)
        Xn = X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)
        S = Xn @ Xn.T
        np.fill_diagonal(S, -np.inf)
        k = min(top_n, len(grp) - 1)
        if k <= 0:
            continue
        order = np.argsort(-S, axis=1)[:, :k]
        pids = grp.index.get_level_values("player_id").to_numpy()
        frames.append(pd.DataFrame({
            "season": season,
            "player_id": np.repeat(pids, k),
            "comp_player_id": pids[order].ravel(),
            "similarity": ((np.take_along_axis(S, order, axis=1) + 1) / 2).ravel().round(4),
            "rank": np.tile(np.arange(1, k + 1), len(pids)).astype("int64"),
        }))
    return pd.concat(frames, ignore_index=True)
