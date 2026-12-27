"""Keys, tracks and sequences of the SP battle scripts, read and written, and
the marks 16:9 has in them (WIDE_* in decomp/sp/wide/wide.h). What is done
for every key is in decomp/sp/matching/tests/wide_keys.c."""

import ctypes as ct
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from script_assets import first_key, parent, require, tracks, words
from test_bindings import native_adapter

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


def compiled(folder, name):
    """A file of decomp/sp/matching/tests, compiled there unless it is already."""
    made = Path(folder) / (name + "-O2.so")
    return ct.CDLL(str(made)) if made.exists() else native_adapter(folder, "-O2", name)


loaded = []


def native(folder=None):
    """wide_keys.c. folder: where it is compiled, or was; the first call says."""
    if loaded:
        return loaded[0]
    with TemporaryDirectory() as tmp:
        c = compiled(folder or tmp, "wide_keys")
    require(c.key_size() == KEYS.itemsize, "layouts")
    p, i = ct.c_void_p, ct.c_int
    c.write_keys.argtypes = [p, i, p, p, p, p]
    c.read_keys.argtypes = [p, i, i, i, p]
    c.lean_keys.argtypes = [p, i, i, i, p, p]
    c.find_keys.argtypes = [p, p, i, p, i, p]
    loaded.append(c)
    return c


def read_track(d, i, p, stop):
    """The keys of a track as KEYS, each with what the ones before it set."""
    keys = np.zeros(d[p + 2] | d[p + 3] << 8, KEYS)
    require(len(keys) and native().read_keys(d, first_key(d, i, p), stop, len(keys), keys.ctypes.data), "keys")
    return keys


def keys_at(times, sprites):
    """These sprites as KEYS."""
    keys = np.zeros(len(times), KEYS)
    keys["time"], keys["s"] = times, sprites
    return keys


def write_track(keys, kind=2, head=b"", told={}):
    """A track but for its parent. keys: KEYS; head: what this kind has before
    them; told: {time: its commands}. The first key also resets what later ones
    set, because a sequence that repeats decodes it over the last."""
    todo = [told.get(t, ()) for t in keys["time"].tolist()] if told else []
    blobs = [b"".join(q) for q in todo]
    sizes = np.array([len(q) for q in blobs], "<i4")
    out = ct.create_string_buffer(len(keys) * 52 + int(sizes.sum()) + 1)
    keys = np.ascontiguousarray(keys)
    size = native().write_keys(keys.ctypes.data, len(keys), bytes(map(len, todo)) if told else None,
                               sizes.ctypes.data, b"".join(blobs), out)
    require(size > 0, "a scale no key can hold")
    return struct.pack("<BH", kind, len(keys)) + head + out.raw[:size]


def keys_of(want, show, times):
    """Fewest keys that give sprites want[t] where show[t] is 1, and nothing
    where it is 0; -1: either. None if it never shows. Colours and shapes that
    slide from one of the picture's own keys, at `times`, to the next keep
    sliding; anything else that changes gets a key a clock. What shows nothing
    stays as it was last: then showing it changes one field."""
    want, show, times = np.ascontiguousarray(want), np.array(show, "<i4"), np.array(times, "<i4")
    out = np.empty(len(want), KEYS)
    n = native().find_keys(want.ctypes.data, show.ctypes.data, len(want), times.ctypes.data, len(times), out.ctypes.data)
    return out[:n].copy() if n else None


def for_43(d, i, p, stop, clocks=None):
    """The same track, for 4:3 only. clocks: only for these, True or False
    each, which change where the track has a key."""
    keys = read_track(d, i, p, stop).copy()
    require(d[p + 1] in (0, 2, 3) and not keys["commands"].any(), "commands on a picture")
    # Not where it is hidden: there the mark would mean 16:9 alone.
    mine = keys["s"]["b"] & np.uint32(HIDDEN) == 0
    if clocks is not None:
        mine &= clocks[np.minimum(keys["time"], len(clocks) - 1)]
    keys["s"]["b"] |= np.where(mine, WIDE, 0).astype(np.uint32)
    return write_track(keys, d[p + 1])


def note(views):
    """Keys of the track view_note reads. views: {clock: (zoom, shift, lift)}."""
    times, keys, last = [], [], None
    for t in range(max(views) + 1):
        if t not in views or views[t] == last:
            continue
        last = views[t]
        q = DEFAULT.copy()
        q["b"], q["u"] = HIDDEN | WIDE | UPRIGHT, 0
        q["v"], q["cx"], q["cy"] = round(last[0] * 4096), round(last[1] * 16), round(last[2] * 16)
        times.append(t)
        keys.append(q)
    if keys and times[0]:
        times.insert(0, 0)
        keys.insert(0, keys[0])
    return keys_at(times, np.array(keys, SPRITE))


def is_note(s):
    """Whether one of these sprites is what view_note reads."""
    mark = np.uint32(HIDDEN | WIDE)
    return bool(((s["u"] == 0) & (s["b"] & mark == mark)).any())


def write_sequence(d, seq, added, own):
    """The sequence with the tracks `own` ({track: bytes}) in place of its own
    and added[track], [(keys, index of the parent among these, -1 for the
    picture)], right after its picture's track."""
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
            up = place[i] if under < 0 else base + under
            body.append((up, write_track(keys)))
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
    n, left = blob[2] | blob[3] << 8, ct.c_int()
    out = ct.create_string_buffer(n * 52 + 1)
    size = native().lean_keys(blob, 4, len(blob), n, out, ct.byref(left))
    require(size >= 0, "keys")
    if not size or 4 + size >= len(blob):
        return blob
    return blob[:2] + struct.pack("<H", left.value) + out.raw[:size]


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
