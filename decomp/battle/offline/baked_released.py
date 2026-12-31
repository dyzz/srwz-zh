"""Measure final ground draws without a live parent at submission.

Such draws have no reliable script header. Match the two apertures by
field, sprite and occurrence. The previous tag is a hint, never a reason
to suppress a finding. The per-draw subtraction uses the GS submission
index, even when a pointer is reused in the same field.
"""

from collections import Counter
from dataclasses import dataclass

from baked_detached import Pixels
from baked_guard import probe
from baked_mounts import verify
from baked_projection import spans
from baked_review import check


@dataclass(frozen=True)
class Released:
    source: int
    previous: int
    width: int
    height: int
    box: tuple
    pixels: Pixels


def decode(data, clocks):
    lines = data.splitlines()
    check(lines and lines[-1] == f"end,{len(lines)-1}".encode(), "incomplete released shadow trace")
    observed, occurrences = {}, Counter()
    prior = (0, 0)
    for line in lines[:-1]:
        cols = tuple(map(int, line.split(b",")))
        check(len(cols) == 14, "released shadow columns")
        f, source, address, tag, w, h, l, r, t, b, left, right, middle, peak = cols
        check(f > 0 and source > 0 and (f, source) > prior, "released shadow submission order")
        prior = f, source
        check(224 <= address < 0x2000000 and tag >= -1 and 0 <= w <= 65535 and 0 <= h <= 65535,
              "released shadow identity")
        pixels = Pixels(left, right, middle, peak)
        if pixels.total:
            check(0 <= l < r <= 640 and 0 <= t < b <= 184 and pixels.total <= (r-l)*(b-t)
                  and (not left or l < 80) and (not right or r > 560), "released shadow extent")
        key = f, address
        observed[f, address, occurrences[key]] = Released(source, tag, w, h, (l, r, t, b), pixels)
        occurrences[key] += 1
    return observed


def compare(wide, plain, clocks):
    check(wide.keys() == plain.keys(), "different released shadows at 4:3")
    results = []
    for k, v in wide.items():
        u = plain[k]
        check((v.previous, v.width, v.height) == (u.previous, u.width, u.height),
              "released shadow identity changed")
        if not v.pixels.edges:
            continue
        f, address, occurrence = k
        # Script dispatch may end one field before the last sprite.
        group, scene, clock = clocks.get(f, (-1, -1, -1))
        results.append(dict(field=f, address=address, occurrence=occurrence, source=v.source,
                            group=group, scene=scene, clock=clock, previous=v.previous,
                            box=v.box, left=v.pixels.left, right=v.pixels.right,
                            peak=v.pixels.power, plain=u.pixels.total, wide=v.pixels.total))
    return results


def control(cmd, env, folder, files, row, path, *, trace=None):
    clocks = spans(files[1])
    wide = decode(path.read_bytes() if trace is None else trace, clocks)
    if not any(v.pixels.edges for v in wide.values()):
        return len(wide), []
    plain = list(cmd)
    plain[3] = "0"
    path.unlink(missing_ok=True)
    run = probe(plain, dict(env, SHADOW_RELEASES=str(path)), folder)
    check(run[0]["size"] == row["size"] and run[1] == files[0] and spans(run[2]) == clocks,
          "released shadow control execution")
    return len(wide), compare(wide, decode(path.read_bytes(), clocks), clocks)


def inspect(cmd, env, folder, files, row):
    """Standalone check when older receipts contain no unparented draws."""
    path = folder / "releases.csv"
    path.unlink(missing_ok=True)
    run = probe(cmd, dict(env, SHADOW_RELEASES=str(path)), folder)
    verify(files, row, run)
    return control(cmd, env, folder, files, row, path)
