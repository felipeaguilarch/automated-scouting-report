"""Percentile -> band lookup. Shared by chart colours and text adjectives."""

import math

from core.config import Band


def band_for(percentile: float | None, bands: tuple[Band, ...]) -> Band | None:
    """First band (highest first) whose `min` the percentile meets. None if missing."""
    if percentile is None or math.isnan(percentile):
        return None
    for band in bands:
        if percentile >= band.min:
            return band
    return bands[-1]


def band_word(percentile: float | None, bands: tuple[Band, ...]) -> str:
    band = band_for(percentile, bands)
    return band.word if band else "unmeasured"


def band_color(percentile: float | None, bands: tuple[Band, ...], missing: str = "#CCCCCC") -> str:
    band = band_for(percentile, bands)
    return band.color if band else missing
