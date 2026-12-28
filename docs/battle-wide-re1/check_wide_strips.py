"""Is every drawn border as wide as 16:9 shows it?

    [SRWZ_EDITION=original|best] [SRWZ_DISC=ISO] check_wide_strips.py [--only TWP:285] [--workers 8]

Two questions, over every frame of the files that wide-strips.csv lists. Does
16:9 reach the end of a drawn side while something is left there, that is, has
the light not faded out nor the outline closed (lacks)? And does that end show,
or is it behind another picture, or its parent clear? For that the frame is
drawn twice, the second time with the last lines of the drawing in another
colour.

A line per drawn side: the texels it has, and if it is too narrow, how many more
it needs, in how many clocks, and where that is worst. Exit code 1 if one is
that wide-strips.csv does not pass (`short`: how many it may lack, looked at).
A drawing to be ordered is measured the same way: list it, with any picture of
the least width, and take what this asks for.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import multiprocessing
from tempfile import TemporaryDirectory
import zlib

import numpy as np

from bake_wide_pieces import Baker, Sequence, of
from script_assets import EDITION, sp_number, sp_numbers
from srwz.psmt4 import _stored_location
from srwz.tim2_writeback import _psmt8_stored_offset
import wide_strips
from wide_player import archive, media, shot, tops
from wide_strips import PLAIN, SIDES, box, drawing, window
from wide_textures import Textures

FAR = 256    # how far past the end of a drawn side to look
FAINT = 12   # of 255: what an end may still have where 16:9 goes on past it
RUN = 5      # screen lines that an end has to be broken for
PAST = 2     # screen units that 16:9 has to go on for
END = 3      # last lines of a drawing that get another colour
ODD = 24     # of 255: how much of that has to show
WINDOW = 186  # line of the screen at which the message window begins, of 224


def last(row):
    """{side: the colours of the drawing's outermost line there}"""
    index, colours, _ = drawing(row)
    ox, oy = row["origin"]
    out = {}
    for side in SIDES:
        if row[side]:
            x, y, w, h = box(row, side)
            cut = colours[index[oy + y:oy + y + h, ox + x:ox + x + w]]
            out[side] = {"left": cut[:, 0], "right": cut[:, -1], "top": cut[0], "bottom": cut[-1]}[side]
    return out


def runs(on):
    edge = np.flatnonzero(np.diff(np.pad(on, 1).astype(int)))
    return list(zip(edge[::2].tolist(), edge[1::2].tolist()))


def lacks(row, s, m, side, poly, line):
    """How many texels more key s at m would need of a drawn side, for all that
    we know of this key alone. line: last()."""
    n, across = row[side], side in ("left", "right")
    on = window(row | {side: n + FAR}, side, poly)
    on = on if across else on.T
    past = on[:, :FAR][:, ::-1] if side in ("left", "top") else on[:, n:]
    seen = line[:, 3] * min(int(s["color"][3]), 128) / 128
    if int(s["m"][0]) != PLAIN:  # light: what is black adds nothing
        seen = seen * line[:, :3].max(1) / 255
    cut = past[:, 0] & (seen > FAINT)
    if row["slit"] and across:
        y = int(s["dv"] & 511) - row["rect"][1] + row["up"]
        cut[:max(y, 0)] = cut[y + int(s["v"]):] = False
    along, out = (np.hypot(*q) for q in ((m[2:4], m[:2]) if across else (m[:2], m[2:4])))  # a texel on the screen
    found = [past[a:b].sum(1).max() for a, b in runs(cut) if (b - a) * along >= RUN]
    return max((int(q) for q in found if q * out >= PAST), default=0)


def asked(baker, lib):
    """{(bank, sequence, clock): {(drawing, side): texels it lacks}}"""
    recs, _ = baker.asks(lib)
    lines, out = {row["name"]: last(row) for row in baker.rows}, defaultdict(dict)
    for key, seq in lib.seqs.items():
        if seq["data"] is not lib.data:
            continue
        sq = Sequence(baker.sc.c, seq)
        for r in of(recs, seq["handle"], "handle"):
            s = sq.sample(int(r["track"]))[r["time"]]
            for row in baker.rows:
                for side in wide_strips.shows(row, s, r["m"]):
                    poly = wide_strips.sight(row, s, r["m"], r["seen"])
                    if not poly or row["inside"] and wide_strips.ends_inside(s, r["m"], side):
                        continue
                    more = lacks(row, s, r["m"], side, poly, lines[row["name"]][side])
                    if more:
                        here, what = out[(*key, int(r["time"]))], (row["name"], side)
                        here[what] = max(more, here.get(what, 0))
    return dict(out)


def marked(d, row, side, parts):
    """The baked file with the last lines of a drawn side in another colour, where they have any."""
    t, out, (_, colours, _) = Textures(d), bytearray(d), drawing(row)
    solid = np.flatnonzero(colours[:, 3] >= 128)
    other = [int(solid[np.abs(colours[solid, :3] - c[:3]).sum(1).argmax()]) if c[3] else i for i, c in enumerate(colours)]
    x, y, w, h = box(row, side)
    for q in parts:
        kind = 4 if q.m3 & 3 else 5
        p = t.packs[kind][1][q.m3 >> 2 & 15]
        base = p.offset + p.header_size
        for j in range(q.h):
            for i in range(q.w):
                a, b = q.x + i * q.size, q.y + j * q.size
                if {"left": a - x, "right": x + w - q.size - a, "top": b - y, "bottom": y + h - q.size - b}[side] >= END:
                    continue
                if kind == 5:
                    at = base + _psmt8_stored_offset(q.u + i, q.v + j, p.width)
                    out[at] = other[out[at]]
                else:
                    at, high = _stored_location(q.u + i, q.v + j, p.width, p.height, row_major_pages=True)
                    v = out[base + at] >> 4 * high & 15
                    v = (v + 6) % 15 + 1 if v else 0  # 0 is clear, see sixteen
                    out[base + at] = out[base + at] & (15 if high else 240) | v << 4 * high
    return bytes(out)


def shots(baker, member, d, clocks):
    """((bank, sequence, clock), where in the play, picture) of every frame that has one of these clocks."""
    name, n = member
    baker.start(name, n)
    lib = baker.library(d, list(archive(name).resources(n, d)))
    plays = [(top, baker.play(lib, top)) for top in tops(lib, baker.place)]
    plays += [(top, ((clock, frame, None) for clock, frame in frames)) for top, frames in baker.triples(lib)]
    for top, play in plays:
        for clock, frame, _ in play:
            keys = {s["handle"]: k for k, s in lib.seqs.items()}
            here = [w for q in frame if (w := (*keys.get(q[0], (None, None)), int(q[1]))) in clocks]
            if here:
                yield here, (top, clock), np.clip(shot(baker.sc, frame, 1), 0, 255).astype(np.uint8)


def differs(a, b, side, whole):
    """Do two pictures differ over RUN lines along that side?"""
    on = (np.abs(a.astype(int) - b.astype(int)).max(2) >= ODD)[:None if whole else WINDOW]
    return any(hi - lo >= RUN for lo, hi in runs(on.any(1 if side in ("left", "right") else 0)))


def one(member):
    """[(row, side, {clock of a sequence: (texels, where in the play)})]"""
    with TemporaryDirectory() as folder:
        baker = Baker(folder)
        baker.start(*member)
        rows = baker.rows
        want = asked(baker, baker.library(*media(*member)))
        d = baker.bake(*member)[0] if want else b""
        parts, plain, out = dict(baker.parts), {}, []
        if want:
            plain = {at: zlib.compress(p.tobytes(), 1) for _, at, p in shots(baker, member, d, want)}
        for row in rows:
            for side in SIDES:
                what, bad = (row["name"], side), {}
                clocks = {w: q[what] for w, q in want.items() if what in q}
                if clocks:
                    new = marked(d, row, side, parts[what])
                    for here, at, picture in shots(baker, member, new, clocks):
                        was = np.frombuffer(zlib.decompress(plain[at]), np.uint8).reshape(picture.shape)
                        if differs(picture, was, side, baker.place):
                            for w in here:
                                bad[w] = clocks[w], at
                if row[side]:
                    out.append((row, side, len(clocks), bad))
        return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", metavar="ARCHIVE:N")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    drawn = wide_strips.listed()
    members = [k for k, v in sorted(sp_numbers().items()) if (k[0], sp_number(*k)) in drawn and
               (f"{k[0]}:{k[1]}" in args.only if args.only else EDITION == "sp" or v[1] == "other")]
    narrow = 0
    with ProcessPoolExecutor(args.workers, multiprocessing.get_context("spawn")) as pool:
        for (name, n), found in zip(members, pool.map(one, members)):
            for row, side, behind, bad in found:
                line = f"{name} {n} {row['name']} {side} {row[side]}"
                if bad and (most := max(q[0] for q in bad.values())) <= row["short"].get(side, 0):
                    line += f" short of {most} in {len(bad)} clocks, passed"
                elif bad:
                    (bank, sequence, clock), (more, (top, at)) = max(bad.items(), key=lambda q: q[1][0])
                    narrow += 1
                    line += f" short of {more} in {len(bad)} clocks: {bank},{sequence} clock {clock}, in {','.join(map(str, top))} at {at}"
                elif behind:
                    line += f" ends unseen in {behind} clocks"
                print(line, flush=True)
    print(f"{len(members)} files, {narrow} sides too narrow")
    raise SystemExit(narrow > 0)


if __name__ == "__main__":
    main()
