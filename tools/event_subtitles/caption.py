"""One centred caption line in the large proportional cell of each edition."""

from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
METRICS = ROOT / "shared/text-layout/proportional-metrics.mjs"
# Narrow Latin is drawn only in cell sizes the edition registers as a scene.
SCENE = {"original": "main_scroll", "best": "main_scroll", "sp": "sp_scroll"}
CELL = {"original": (24, 12), "best": (24, 12), "sp": (25, 12)}
LIMIT = 620  # of the 640-wide screen


@lru_cache(None)
def profile(edition):
    data = json.loads(METRICS.read_text(encoding="utf8").split(" = ", 1)[1].rstrip(";\n"))
    return data["profiles"][SCENE[edition]]


def width(text, edition):
    """Pixels the line advances when the game draws it."""
    p, cell = profile(edition), CELL[edition][0]
    total = 0
    for i, c in enumerate(text):
        c = "！" if c == "!" else c
        metric = p["glyphs"].get(c) or p["punctuation"].get(c) or p["cjkPunctuation"].get(c)
        if c == " " and all(n in p["glyphs"] for n in (text[i - 1:i], text[i + 1:i + 2])):
            metric = p["space"]
        total += metric["advance"] if metric else cell
    return total


def line(text, codes, edition):
    """(string bytes, X of its first cell measured from the screen centre)."""
    w, h = CELL[edition]
    size = width(text, edition)
    if size > LIMIT:
        raise ValueError(f"caption is {size} pixels wide: {text}")
    data = bytes([0x32, w, 0x33, h, 0x34, w]) + b"".join(codes[c].to_bytes(2, "big") for c in text) + bytes(2)
    return data, -(size // 2)
