import pytest

from core.text_utils import normalize_name
from data.resolve import resolve_player


@pytest.fixture(scope="module")
def tables(mock):
    return mock.players(), mock.player_seasons()


def _resolve(tables, query, **kw):
    players, ps = tables
    return resolve_player(query, players, ps, **kw)


def _unique_name_rows(players):
    counts = players["name_normalized"].value_counts()
    return players[players["name_normalized"].map(counts) == 1]


def test_exact_name(tables):
    row = _unique_name_rows(tables[0]).iloc[0]
    res = _resolve(tables, row["name"])
    assert res.status == "found" and res.player_id == row["player_id"]


def test_accent_and_case_insensitive(tables):
    uniq = _unique_name_rows(tables[0])
    row = uniq[uniq["name"].str.lower() != uniq["name_normalized"]].iloc[0]   # has accents
    res = _resolve(tables, "  " + row["name_normalized"].upper() + " ")
    assert res.status == "found" and res.player_id == row["player_id"]


def test_alias(tables):
    players = tables[0]
    exploded = players[["player_id", "aliases"]].explode("aliases").dropna()
    exploded["norm"] = exploded["aliases"].map(normalize_name)
    taken = set(players["name_normalized"])
    counts = exploded["norm"].value_counts()
    row = exploded[(exploded["norm"].map(counts) == 1) & ~exploded["norm"].isin(taken)]
    row = row[row["norm"].str.contains(" ")].iloc[0]                         # "L. Silva" style
    res = _resolve(tables, row["aliases"])
    assert res.status == "found" and res.player_id == row["player_id"]


def test_small_typo_still_finds_player(tables):
    uniq = _unique_name_rows(tables[0])
    row = uniq[uniq["name"].str.len() >= 16].iloc[0]
    typo = row["name"][:-2] + row["name"][-1]                                # drop one letter
    res = _resolve(tables, typo)
    top = res.player_id or (res.candidates[0].player_id if res.candidates else None)
    assert res.status in ("found", "ambiguous") and top == row["player_id"]


def test_duplicate_full_name_is_ambiguous(tables):
    players = tables[0]
    dup = players[players["name_normalized"].duplicated(keep=False)]
    name = dup.iloc[0]["name"]
    expected = set(dup[dup["name"] == name]["player_id"])
    res = _resolve(tables, name)
    assert res.status == "ambiguous" and res.player_id is None
    assert expected <= {c.player_id for c in res.candidates}
    assert all(c.club or c.age for c in res.candidates), "candidates need club/age so a human can choose"


def test_common_surname_alone_does_not_pick_someone(tables):
    surname = tables[0]["short_name"].value_counts().index[0]
    assert _resolve(tables, surname).status != "found"


def test_garbage_is_not_found(tables):
    res = _resolve(tables, "zzqxv wvvbb")
    assert res.status == "not_found" and res.player_id is None
