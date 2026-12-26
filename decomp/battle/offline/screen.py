"""Fixed per-frame signals, independent from script ID, key number, and weapon names."""


def edge(r, side):
    # Preserve v21 RGB thresholds. An additional hard rim may also be
    # visible where a projected occluder, unlike the background, ends.
    p = side + "plane_"
    f = side + "frag_"
    null = (r[side + "hole_rows"] >= 12 and r[side + "hole_max"] >= 2) or r[
        side + "back"
    ] >= 20
    plane = r[p + "strong"] >= 64 or r[p + "rows"] >= 120 and r[p + "strong"] >= 24
    gradient = r[f + "kind"] in (6, 7) and r[f + "strong"] >= 120 and r[f + "h"] >= 224
    vert = r[side + "peak"] >= 90
    slim = r[side + "thin"] >= 24
    diag = r[side + "diag"] >= 47
    return (null, plane or gradient, vert, slim, diag)


def trigger(r):
    return any(any(edge(r, x)) for x in "lr")


def actor(a):
    flank = a["left"] + a["right"]
    # Use visible pixels on the source field, not the full-resolution output.
    return (
        a["kind"] in (128, 129)
        and abs(a["x"] - 2048) > 320
        and abs(a["lx"]) >= 144
        and flank >= 512
        and a["mid"] * 8 <= flank
    )


def secondary(a):
    flank = a["left"] + a["right"]
    return abs(a["x"] - 2048) > 320 and flank >= 12 and a["mid"] <= max(24, flank // 8)


def timing(a):
    return (
        a["kind"] in (128, 129)
        and abs(a["x"] - 2048) > 320
        and 12 <= a["left"] + a["right"]
        and a["mid"] <= 24
    )
