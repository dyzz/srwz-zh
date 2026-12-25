"""Keys, tracks and sequences of the SP battle scripts, read and written, and
the marks 16:9 has in them (WIDE_* in decomp/sp/wide/wide.h)."""

import struct

import numpy as np

from script_assets import decode, parent, require, tracks, words

SPRITE = np.dtype([(n, "<i2") for n in "xyzw"] + [(n, "<f4") for n in ("sx", "sy", "rot")]
                  + [("color", "u1", 4), ("a", "<u4"), ("b", "<u4")]
                  + [(n, "<i2") for n in ("u", "v", "du", "dv", "cx", "cy")] + [("m", "u1", 8)])
KEYS = np.dtype([("time", "<u2"), ("commands", "u1"), ("pad", "u1"), ("at", "<u4"), ("s", SPRITE)])
# Flags of a sprite (SpriteBits).
HIDDEN, TINT, EXPLICIT, SOLID, LINEAR, SKIP_TEX2 = 1 << 31, 1 << 30, 1 << 28, 1 << 14, 1 << 13, 1 << 12
DEEPER = 1 << 29    # z counts
UPRIGHT = 1 << 22   # stands in the scene, mirrored with it, not on its parent
MODE, ALONGX, REVERSE, FLIP = 0x300, 1 << 10, 1 << 11, {0: 1 << 21, 1: 1 << 20}
SLIDES = 0xFC       # what blend_key turns evenly into the next key's: among them
COLOR_SLIDES, BOX_SLIDES, SHAPE_SLIDES = 1 << 3, 1 << 4, 1 << 7  # m[4:]
WIDE = 1 << 23      # no script uses it; on a hidden picture: 16:9 shows it, on any other: 16:9 does not
TRACKS = 1023       # the count's and parents' high bits: see script_assets.high

DEFAULT = np.zeros((), SPRITE)
DEFAULT["sx"] = DEFAULT["sy"] = 4096
DEFAULT["color"] = 128
DEFAULT["u"] = DEFAULT["v"] = 8
DEFAULT["m"][0] = 68
# Key fields in stream order: mask bit, offset in Sprite, width there.
FIELDS = [(4, 20), (8, 0), (16, 4), (64, 40), (128, 32), (256, 36), (512, 44), (1024, 48), (2048, 28)]
ORDER = [1, 2] + [bit for bit, _ in FIELDS]


def field_bytes(s):
    """A sprite as {mask bit: four stream bytes}."""
    raw = s.tobytes()
    out = {1: struct.pack("<hh", int(s["sx"]), int(s["sy"])), 2: struct.pack("<i", int(s["rot"]))}
    out.update((bit, raw[at:at + 4]) for bit, at in FIELDS)
    return out


BLANK = field_bytes(DEFAULT)


def read_track(d, i, p, stop):
    """The keys of a track as KEYS."""
    return np.frombuffer(decode(d, i, p, stop)[1], KEYS)


def write_track(keys, kind=2, head=b"", told={}):
    """A track but for its parent. keys: [(time, sprite)]; head: what this kind
    has before them; told: {time: its commands}. The first key also resets what
    later ones set, because a sequence that repeats decodes it over the last."""
    rows = [(t, field_bytes(s)) for t, s in keys]
    moving = {b for _, r in rows for b in ORDER if r[b] != rows[0][1][b]}
    out, last = [struct.pack("<BH", kind, len(rows)), head], BLANK
    for n, (t, r) in enumerate(rows):
        bits = [b for b in ORDER if r[b] != last[b] or (not n and b in moving)]
        todo = told.get(t, ())
        out += struct.pack("<HBBI", t, len(todo), 0, sum(bits)), *(r[b] for b in bits), *todo
        last = r
    return b"".join(out)


def keys_of(want, show, times):
    """Fewest keys that give sprites want[t] where show[t] is 1, and nothing
    where it is 0; -1: either. Colours and shapes that slide from one of the
    picture's own keys, at `times`, to the next keep sliding; anything else
    that changes gets a key a clock."""
    n = len(want)
    # No size yet shows nothing, and no width would read as a note.
    show = np.where((want["u"] == 0) | (want["v"] == 0), 0, show)
    if not (show == 1).any():
        return None
    for order in (range(1, n), range(n - 2, -1, -1)):
        for t in order:
            if show[t] < 0:
                show[t] = show[t - order.step]
    s = want.copy()
    s["b"] = s["b"] & ~np.uint32(SLIDES) | np.uint32(HIDDEN | WIDE)
    first = int(np.argmax(show == 1))
    s[:first] = s[first]  # so that showing it changes one field
    s = s[np.maximum.accumulate(np.where(show != 0, np.arange(n), 0))]  # the last shown stays
    s["b"][show == 0] &= ~np.uint32(WIDE)
    marks = {0}
    for a, b in zip(times, times[1:]):
        if b >= n or b <= a + 1 or not show[a:b + 1].all():
            continue
        for bit, part in ((COLOR_SLIDES, np.column_stack([s["color"], s["m"][:, 1]])[a:b + 1]),
                          (SHAPE_SLIDES, s["m"][a:b + 1, 4:])):
            if bit == SHAPE_SLIDES and (s["b"][a:b] & MODE != 0x200).any() or (part[:-1] == part[0]).all():
                continue
            line = part[0] + (part[-1].astype(float) - part[0]) * (np.arange(b - a)[:, None] / (b - a))
            if np.abs(line - part[:-1]).max() <= 1.01:
                s["b"][a:b] |= np.uint32(bit)
                marks |= {a, b}
    a, b = s[1:], s[:-1]
    same = np.ones(n - 1, bool)
    for f in ("x", "y", "z", "w", "sx", "sy", "u", "v", "du", "dv", "cx", "cy", "b"):
        same &= a[f] == b[f]
    alike = a["m"] == b["m"]
    same &= (a["b"] & COLOR_SLIDES > 0) | (a["color"] == b["color"]).all(1) & alike[:, 1]
    same &= alike[:, [0, 2, 3]].all(1) & ((a["b"] & SHAPE_SLIDES > 0) | alike[:, 4:].all(1))
    return [(t, s[t].copy()) for t in sorted(marks | set((np.flatnonzero(~same) + 1).tolist()))]


def for_43(d, i, p, stop):
    """The same track, for 4:3 only."""
    keys = read_track(d, i, p, stop).copy()
    require(d[p + 1] in (0, 2, 3) and not keys["commands"].any(), "commands on a picture")
    # Not where it is hidden: there the mark would mean 16:9 alone.
    keys["s"]["b"] |= np.where(keys["s"]["b"] & np.uint32(HIDDEN), 0, WIDE).astype(np.uint32)
    return write_track([(int(q["time"]), q["s"]) for q in keys], d[p + 1])


def note(views):
    """Keys of the track view_note reads. views: {clock: (zoom, shift, lift)}."""
    keys, last = [], None
    for t in range(max(views) + 1):
        if t not in views or views[t] == last:
            continue
        last = views[t]
        q = DEFAULT.copy()
        q["b"], q["u"] = HIDDEN | WIDE | UPRIGHT, 0
        q["v"], q["cx"], q["cy"] = round(last[0] * 4096), round(last[1] * 16), round(last[2] * 16)
        keys.append((t, q))
    if keys and keys[0][0]:
        keys.insert(0, (0, keys[0][1]))
    return keys


def is_note(s):
    return not s["u"] and int(s["b"]) & (HIDDEN | WIDE) == HIDDEN | WIDE


def write_sequence(d, seq, added, own):
    """The sequence with the tracks `own` ({track: bytes}) in place of its own
    and added[track], [(keys, index of the parent among these or -1)], right
    after its picture's track."""
    start, cam = seq["seq"], seq["cam"]
    head, body, place = b"", [], {}
    for i, p, stop in tracks(d, start, seq["end"]):
        if i < 0:
            head = d[p:stop]
            continue
        place[i] = len(body)
        body.append((place[parent(d, start, i, p)] if i else d[p], own.get(i + cam, d[p + 1:stop])))
        base = len(body)
        for keys, under in added.get(i + cam, ()):
            body.append((place[i] if under < 0 else base + under, write_track(keys)))
    n = len(body)
    require(n <= TRACKS, "track count")
    offs, at = [], len(head) // 4
    for i, (up, blob) in enumerate(body):
        offs.append(at | (up if i else n) >> 8 << 30)
        at += (1 + len(blob)) // 4
    offs.append(at)
    return struct.pack("<BBH", n & 255, cam, seq["length"]) + struct.pack(f"<{n + 1}I", *offs) + head + \
        b"".join(bytes([up & 255]) + blob for up, blob in body)


def lean(blob, i):
    """A track without fields that keep their value and keys that change
    nothing."""
    if i <= 0 or blob[1] not in (0, 2, 3):
        return blob
    keys = read_track(blob, i, 0, len(blob))
    if keys["commands"].any():
        return blob
    rows = [(int(q["time"]), q["s"]) for q in keys]
    rows = [q for q, was in zip(rows, [None] + rows) if not was or int(was[1]["b"]) & SLIDES
            or field_bytes(q[1]) != field_bytes(was[1])]
    return min(blob, blob[:1] + write_track(rows, blob[1]), key=len)


def share(seqs, small):
    """The same sequences with every track laid down once: its offset may lead
    into an earlier one, backwards, as the game adds it in 32 bits. The disc
    writes such tracks out each time. small > 1: and each made lean."""
    laid, out, at = {}, [], 0
    for s in seqs:
        body, offs = [], []
        start = at + 8 + 4 * (len(list(tracks(s, 0, len(s)))) - s[1])
        end = start
        for i, p, stop in tracks(s, 0, len(s)):
            blob = lean(s[p:stop], i) if small > 1 else s[p:stop]
            if i >= 0:
                if blob not in laid:
                    laid[blob] = end
                offs.append((laid[blob] - start) // 4 & 0x3FFFFFFF | words(s, 4 + 4 * i, 1)[0] >> 30 << 30)
            if i < 0 or laid[blob] == end:
                body.append(blob)
                end += len(blob)
        offs.append((end - start) // 4)
        out.append(s[:4] + struct.pack(f"<{len(offs)}I", *offs) + b"".join(body))
        at = end
    return out
