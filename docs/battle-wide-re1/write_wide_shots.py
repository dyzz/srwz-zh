"""Write decomp/sp/wide/rules/shot_keys.h from shots.txt."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIST = HERE / "shots.txt"
HEADER = HERE.parents[1] / "decomp/sp/wide/rules/shot_keys.h"
NONE = 127       # no highest row: 508, below any picture
FIXED = -128     # plus 60 (zoom - 1), 1..20; the row then counts in halves
LAYERS = {"right": 0, "stretch": 1}  # with an enlargement of 1
FADES = {"in": 1, "out": 2}  # FIGURE_FADES_*


def focus(kind, rest):
    """The two numbers of focus_rows."""
    if kind == "rows":
        pair = [NONE if v == "-" else round(int(v) / 4) for v in rest]
        if pair[0] < -100:
            raise ValueError(rest)
    elif kind in LAYERS and not rest:
        pair = [FIXED, LAYERS[kind]]
    else:
        zoom = {"zoom": lambda: float(rest[0]), "top": lambda: 4 / 3}[kind]()
        pair = [FIXED + round(60 * (zoom - 1)), round(2 * float(rest[-1]))]
        if not FIXED < pair[0] <= FIXED + 20:  # find_focus takes others for rows
            raise ValueError(rest)
    if len(pair) != 2 or not all(-128 <= v <= 127 for v in pair):
        raise ValueError(rest)
    return pair


def lists():
    """({key: fades}, {key: rows})"""
    figures, rows = {}, {}
    for line in LIST.read_text().splitlines():
        key, kind, *rest = line.split("#")[0].split() or (None, None)
        if not key:
            continue
        to = figures if kind == "figure" else rows
        if key in to:
            raise ValueError(f"{key} is listed twice")
        to[key] = sum(FADES[v] for v in rest) if kind == "figure" else focus(kind, rest)
    return dict(sorted(figures.items())), dict(sorted(rows.items()))


def table(values, wide):
    return ",\n".join("    " + ", ".join(values[i:i + wide]) for i in range(0, len(values), wide))


def text():
    figures, rows = lists()
    return f"""/* Written by docs/battle-wide-re1/write_wide_shots.py from shots.txt. */

/* Pictures whose face or machine ends at a 4:3 border, and FIGURE_FADES_* of
 * each. */
#define FIGURES {len(figures)}
static const u32 figure_keys[FIGURES] = {{
{table([f"0x{k}" for k in figures], 6)}}};
static const u8 figure_fades[FIGURES] = {{
{table([str(v) for v in figures.values()], 24)}}};

/* Pictures whose eyes or mouth say which rows an enlarged shot shows: the
 * highest and lowest row to keep, in fours of the picture's rows; or
 * FOCUS_FIXED + 60 (zoom - 1) and the shot's first row in halves. At no
 * enlargement: 0 to move this picture right, 1 to stretch the backdrops. */
#define FOCUSES {len(rows)}
static const u32 focus_keys[FOCUSES] = {{
{table([f"0x{k}" for k in rows], 6)}}};
#define FOCUS_FIXED -128
static const s8 focus_rows[FOCUSES][2] = {{
{table([f"{{{a}, {b}}}" for a, b in rows.values()], 6)}}};
"""


if __name__ == "__main__":
    HEADER.write_text(text())
