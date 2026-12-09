"""Small string helpers used across the project."""

import math
import re
import unicodedata

# Letters NFKD can't decompose into base + accent.
_SPECIAL = str.maketrans({
    "ø": "o", "Ø": "O", "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE",
    "ß": "ss", "ł": "l", "Ł": "L", "đ": "d", "Đ": "D", "ı": "i", "þ": "th",
})


def normalize_name(name: str) -> str:
    """Accent-fold, lowercase and strip punctuation, for matching.

    "N'Golo Kanté" -> "ngolo kante", "Martin Ødegaard" -> "martin odegaard",
    "Saint-Maximin" -> "saint maximin".
    """
    s = name.translate(_SPECIAL)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower()
    s = re.sub(r"['’`.]", "", s)       # apostrophes/dots join: n'golo -> ngolo
    s = re.sub(r"[^a-z0-9]+", " ", s)  # hyphens etc. split: saint-maximin -> saint maximin
    return s.strip()


def slugify(name: str) -> str:
    """Filesystem-safe slug: "Nicolò Barella" -> "nicolo_barella"."""
    return normalize_name(name).replace(" ", "_") or "player"


def ordinal(value: float | None) -> str:
    """89.4 -> "89th", 21 -> "21st", 12 -> "12th". NaN/None -> "–"."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "–"
    n = int(round(value))
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"
