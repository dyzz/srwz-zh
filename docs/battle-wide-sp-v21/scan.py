import json, struct, collections, sys
from pathlib import Path

meta = json.load(open("meta.json"))


def sequences(k, b):
    # sections start after padded offsets
    start = struct.unpack_from("<I", b, 4)[0]
    end = len(b)
    tab = []
    for j in range(start, min(len(b), 256), 4):
        off = struct.unpack_from("<I", b, j)[0]
        tab.append(off)
        if off + ((j + 16) & ~15) == end:
            break
    else:
        raise ValueError("end")
    base = end - tab[-1]
    p = base + tab[1]
    a, n, c, s = struct.unpack_from("<4B", b, p)
    q = p + 4 + 4 * n
    assert b[q] in (s, s - 1), ("sub", p, n, c, s, b[q])
    q += 4 + ((2 * s + 3) & ~3)
    offsets = struct.unpack_from("<%dI" % (c + 1), b, q)
    q += 4 * (c + 1)
    assert offsets[0] == 0 and q + 4 * offsets[-1] <= base + tab[2], (
        "offset",
        p,
        n,
        c,
        s,
        q,
        offsets[:2],
        offsets[-1],
        tab[2],
    )
    for si, idx in enumerate(offsets[:-1]):
        j = q + idx * 4
        no = b[j]
        offs = struct.unpack_from("<%dI" % (no + 1), b, j + 4)
        u = j + 4 * (no + 2)
        assert u + 4 * offs[-1] == q + offsets[si + 1] * 4, (
            "obj",
            si,
            no,
            b[j + 1],
            q + offsets[si + 1] * 4 - u - 4 * offs[-1],
        )
        for oi, v in enumerate(offs[:-1]):
            yield si, oi, u + 4 * v, u + 4 * offs[oi + 1]


def frames(b, j, end):
    n = struct.unpack_from("<H", b, j + 2)[0]
    p = j + 4 + {128: 4, 129: 8, 130: 4, 131: 4}.get(b[j + 1], 0)
    for _ in range(n):
        time, mask = struct.unpack_from("<II", b, p)
        yield p, time, mask
        p += 8 + mask.bit_count() * 4
        for i in range(time >> 16):
            p += 4 + 4 * b[p + 1]
    assert p == end, (hex(j), n, p - end, hex(mask))


import csv, math

out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=True)
rows = []
for k in sorted(meta):
    if not k.startswith("TWP") or meta[k][0] == 64:
        continue
    b = Path("raw/" + k).read_bytes()
    n = int(k[3:])
    hits = {}
    for si, oi, j, end in sequences(k, b):
        sx = sy = 1
        w = h = x = y = a = 0
        prev = None
        for p, t, m in frames(b, j, end):
            if not m & 139:
                continue

            def get(i, fmt="<hh"):
                return struct.unpack_from(
                    fmt, b, p + 8 + 4 * (m & ((1 << i) - 1)).bit_count()
                )

            if m & 1:
                sx, sy = [v / 4096 for v in get(0)]
            if m & 2:
                a = get(1, "<i")[0] / 65536
            if m & 8:
                x, y = get(3)
            if m & 128:
                w, h = get(7, "<HH")
            u, v = abs(sx * w), abs(sy * h)
            t &= 65535

            def hit(tag, score):
                r = [
                    n,
                    tag,
                    round(score, 3),
                    si,
                    oi,
                    t,
                    hex(p),
                    x,
                    y,
                    w,
                    h,
                    round(u, 2),
                    round(v, 2),
                    round(a, 4),
                    *(prev or ["", ""]),
                ]
                if tag not in hits or score > hits[tag][2]:
                    hits[tag] = r

            if 302 <= u <= 430 and 28 <= v <= 265 and abs(x) < 220:
                hit(
                    "seam", 100 - min(abs(u - 320), abs(u - 426.67)) - abs(v - 108) / 12
                )
            if 280 <= u < 700 and 136 <= v <= 460 and 0.01 < abs(a) < 0.49 and w >= 110:
                c, s = abs(math.cos(a * 6.283185)), abs(math.sin(a * 6.283185))
                if 427 * c + 224 * s > u or 427 * s + 224 * c > v:
                    hit("corner", min(u / 427, v / 224) * 100 + min(c, s) * 100)
            if m & 8:
                if prev:
                    pt, px = prev
                    if (
                        0 < t - pt <= 12
                        and 185 <= abs(px) < 1100
                        and abs(x) < 175
                        and abs(x - px) >= 135
                        and (not w or u >= 40)
                    ):
                        hit("entry", min(650, abs(x - px)) / (t - pt))
                prev = t, x
    rows.extend(hits.values())
with open(out / "risk.csv", "w") as f:
    z = csv.writer(f)
    z.writerow(
        "n risk score seq obj t offset x y w h width height rot prevT prevX".split()
    )
    z.writerows(rows)
print(collections.Counter(r[1] for r in rows))
