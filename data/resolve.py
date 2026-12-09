"""Resolve free-text player names to a player_id.

Turns whatever a user types ("Odegaard", "L. Silva", "lucas silva") into one
of three outcomes:

    found       one player is a confident match
    ambiguous   several players match about equally well; the caller asks the user
    not_found   nobody matches well enough; up to three suggestions are returned

Pipeline:
    1. Normalize the query (case, accents, punctuation) the same way stored
       names are normalized.
    2. Search every full name and alias.
    3. Exact match -> score 100. Otherwise fuzzy-score with RapidFuzz's WRatio
       and keep each player's best score.
    4. If a season is given, prefer players who played that season.
    5. Apply the thresholds (`min_score`, `margin`) to decide the status.
    6. Attach club and age so a human can tell candidates apart.

Debug from the command line:
    python -m data.resolve "silva" [--season 2024-25]
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pandas as pd
from rapidfuzz import fuzz, process

from core.text_utils import normalize_name
from data.aggregate_profile import season_reference_date

MAX_CANDIDATES = 10   # longest list worth showing a human for an ambiguous query
N_SUGGESTIONS = 3     # "did you mean" suggestions when nothing matches


@dataclass(frozen=True)
class Candidate:
    player_id: str
    name: str
    score: float                 # 0-100 match score
    club: str | None = None
    age: int | None = None


@dataclass(frozen=True)
class Resolution:
    query: str
    status: Literal["found", "ambiguous", "not_found"]
    player_id: str | None = None             # set only when status == "found"
    candidates: tuple[Candidate, ...] = ()   # best first


class PlayerNotFoundError(LookupError):
    def __init__(self, resolution: Resolution):
        self.resolution = resolution
        super().__init__(f"No player matching '{resolution.query}'")


class AmbiguousPlayerError(LookupError):
    def __init__(self, resolution: Resolution):
        self.resolution = resolution
        super().__init__(f"'{resolution.query}' matches {len(resolution.candidates)} players")


def resolve_player(
    query: str, players: pd.DataFrame, player_seasons: pd.DataFrame, *,
    season: str | None = None, min_score: float = 85.0, margin: float = 5.0,
) -> Resolution:
    """Resolve a free-text player name to a player_id.

    Args:
        query: what the user typed.
        players: the `players` table (see data/contracts.py).
        player_seasons: the `player_seasons` table, for club/age on candidates.
        season: optional; prefer players who played this season.
        min_score: minimum match score (0-100) to count as a match.
        margin: how far ahead of the runner-up the top match must be to be "found".

    Returns:
        A Resolution. Never raises for "no match"; the caller decides what to do.
    """
    clean = normalize_name(query)
    if not clean:
        return Resolution(query=query, status="not_found")

    table = _build_search_table(players)

    exact_ids = table.loc[table["searchable"] == clean, "player_id"].unique()
    if len(exact_ids) > 0:
        scores = pd.Series(100.0, index=exact_ids)
    else:
        scores = _fuzzy_scores(clean, table)

    # Before the decision: a season can turn two identical names into one.
    scores = _prefer_season(scores, player_seasons, season, min_score)
    status, ids = _decide(scores, min_score, margin)

    return Resolution(
        query=query,
        status=status,
        player_id=ids[0] if status == "found" else None,
        candidates=_make_candidates(ids, scores, players, player_seasons, season),
    )


def _build_search_table(players: pd.DataFrame) -> pd.DataFrame:
    """One row per (player_id, searchable string): full name plus every alias.

    Aliases are normalized like the query. The result has a 0..N-1 index,
    which `_fuzzy_scores` relies on to map RapidFuzz results back to rows.
    """
    names = players[["player_id", "name_normalized"]].rename(
        columns={"name_normalized": "searchable"})
    aliases = (
        players[["player_id", "aliases"]]
        .explode("aliases")
        .dropna(subset=["aliases"])
        .rename(columns={"aliases": "searchable"})
    )
    aliases["searchable"] = aliases["searchable"].map(normalize_name)

    table = pd.concat([names, aliases], ignore_index=True)
    table = table[table["searchable"] != ""]
    return table.drop_duplicates().reset_index(drop=True)


def _fuzzy_scores(query: str, table: pd.DataFrame) -> pd.Series:
    """Best WRatio score per player_id, sorted best first.

    Why WRatio rather than token_sort_ratio: WRatio scores partial matches, so
    a surname-only search works ("odegaard" vs "martin odegaard": 90 vs 69.6).
    Its weakness is short queries ("li" scores 90 against many names), but
    many equal scores make the result ambiguous, never a wrong "found".
    """
    matches = process.extract(query, table["searchable"].tolist(),
                              scorer=fuzz.WRatio, limit=None)
    scores = pd.Series({idx: score for _, score, idx in matches}, dtype=float)
    return scores.groupby(table["player_id"]).max().sort_values(ascending=False)


def _prefer_season(scores: pd.Series, player_seasons: pd.DataFrame,
                   season: str | None, min_score: float) -> pd.Series:
    """Keep only players who played `season`, if that leaves a good match.

    If the only good match didn't play that season, keep everyone: the
    pipeline then reports "no data for that season", which is clearer than
    "player not found".
    """
    if season is None:
        return scores
    played = set(player_seasons.loc[player_seasons["season"] == season, "player_id"])
    in_season = scores[scores.index.isin(played)]
    return in_season if (in_season >= min_score).any() else scores


def _decide(scores: pd.Series, min_score: float, margin: float) -> tuple[str, list[str]]:
    """Choose the status and the player_ids to return. `scores` is sorted best first.

    All threshold logic lives here. With the defaults (85, 5):

        top   runner-up   status
        96    60          found
        96    94          ambiguous   (too close to call)
        87    84          ambiguous   (runner-up close, though below min_score)
        70    65          not_found
    """
    if scores.empty:
        return "not_found", []

    top = scores.iloc[0]
    runner_up = scores.iloc[1] if len(scores) > 1 else 0.0

    if top < min_score:
        return "not_found", list(scores.index[:N_SUGGESTIONS])
    if top - runner_up >= margin:
        return "found", [scores.index[0]]

    contenders = scores[(scores >= min_score) & (scores >= top - margin)]
    if len(contenders) < 2:
        contenders = scores.iloc[:2]
    return "ambiguous", list(contenders.index[:MAX_CANDIDATES])


def _make_candidates(player_ids: list[str], scores: pd.Series, players: pd.DataFrame,
                     player_seasons: pd.DataFrame, season: str | None) -> tuple[Candidate, ...]:
    """Build Candidates with club and age from `season`, or each player's latest season.

    Age is taken at the season's reference date (1 Jan), matching the report.
    """
    bio = players.set_index("player_id")

    ps = player_seasons[player_seasons["player_id"].isin(player_ids)].copy()
    # Sort so the season we want comes last per player: the requested one if
    # given, otherwise the most recent ("2024-25" > "2023-24" as text).
    ps["_preferred"] = ps["season"] == season
    ps = ps.sort_values(["_preferred", "season"])
    season_row = ps.drop_duplicates("player_id", keep="last").set_index("player_id")

    out = []
    for pid in player_ids:
        club = age = None
        if pid in season_row.index:
            row = season_row.loc[pid]
            club = row["club"]
            age = _age_on(bio.loc[pid, "dob"], row["season"])
        out.append(Candidate(
            player_id=pid,
            name=bio.loc[pid, "name"],
            score=round(float(scores.get(pid, 0.0)), 1),
            club=club,
            age=age,
        ))
    return tuple(out)


def _age_on(dob, season: str) -> int | None:
    if pd.isna(dob):
        return None
    ref = season_reference_date(season)
    dob = pd.Timestamp(dob).date()
    return ref.year - dob.year - ((ref.month, ref.day) < (dob.month, dob.day))


def _main() -> None:
    """Debug CLI: show the raw fuzzy scores and the final resolution for a query."""
    import argparse

    from core.config import load_config
    from core.log import setup_logging
    from data.sources import get_source

    parser = argparse.ArgumentParser(description="Debug player-name resolution.")
    parser.add_argument("query")
    parser.add_argument("--season", default=None)
    args = parser.parse_args()

    setup_logging(verbose=False)
    cfg = load_config()
    source = get_source(cfg)
    players, player_seasons = source.players(), source.player_seasons()

    scores = _fuzzy_scores(normalize_name(args.query), _build_search_table(players))
    names = players.set_index("player_id")["name"]
    print("Top fuzzy scores:")
    for pid, score in scores.head(8).items():
        print(f"  {score:5.1f}  {pid}  {names[pid]}")

    res = resolve_player(args.query, players, player_seasons, season=args.season)
    print(f"\nStatus: {res.status}   player_id: {res.player_id}")
    for c in res.candidates:
        print(f"  {c.score:5.1f}  {c.name} ({c.club}, {c.age})")


if __name__ == "__main__":
    _main()
