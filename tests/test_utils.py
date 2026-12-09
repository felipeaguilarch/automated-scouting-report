import math

import pytest

from core.bands import band_for, band_word
from core.text_utils import normalize_name, ordinal, slugify


@pytest.mark.parametrize("raw, expected", [
    ("N'Golo Kanté", "ngolo kante"),
    ("Martin Ødegaard", "martin odegaard"),
    ("Allan Saint-Maximin", "allan saint maximin"),
    ("  Çağlar   Söyüncü ", "caglar soyuncu"),
    ("Thomas Müller", "thomas muller"),
])
def test_normalize_name(raw, expected):
    assert normalize_name(raw) == expected


def test_slugify():
    assert slugify("Nicolò Barella") == "nicolo_barella"


@pytest.mark.parametrize("n, expected", [
    (1, "1st"), (2, "2nd"), (3, "3rd"), (4, "4th"), (11, "11th"), (12, "12th"),
    (13, "13th"), (21, "21st"), (22, "22nd"), (89.4, "89th"), (100, "100th"),
])
def test_ordinal(n, expected):
    assert ordinal(n) == expected


def test_ordinal_missing():
    assert ordinal(None) == ordinal(math.nan) == "–"


def test_bands(cfg):
    assert band_for(99, cfg.bands).name == "elite"
    assert band_for(0, cfg.bands).name == "poor"
    assert band_for(None, cfg.bands) is None
    assert band_word(math.nan, cfg.bands) == "unmeasured"
