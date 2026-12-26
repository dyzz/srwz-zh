"""wide_keys.c against models of it in Python, on tracks made by chance. No
disc, no emulator."""

import struct
import unittest
from collections import Counter

import numpy as np

from script_assets import decode
from wide_tracks import (COLOR_SLIDES, DEFAULT, HIDDEN, KEYS, MODE, SHAPE_SLIDES, SLIDES, SPRITE, WIDE, keys_at, keys_of,
                         lean, read_track, write_track)

# Key fields in stream order: mask bit, offset in the sprite.
FIELDS = [(4, 20), (8, 0), (16, 4), (64, 40), (128, 32), (256, 36), (512, 44), (1024, 48), (2048, 28)]
ORDER = [1, 2] + [bit for bit, _ in FIELDS]


def field_bytes(s):
    """A sprite as {mask bit: four stream bytes}."""
    raw = s.tobytes()
    out = {1: struct.pack("<hh", int(s["sx"]), int(s["sy"])), 2: struct.pack("<i", int(s["rot"]))}
    out.update((bit, raw[at:at + 4]) for bit, at in FIELDS)
    return out


def written(keys, told):
    rows = [(t, field_bytes(s)) for t, s in zip(keys["time"].tolist(), keys["s"])]
    moving = {b for _, r in rows for b in ORDER if r[b] != rows[0][1][b]}
    out, last = struct.pack("<BH", 2, len(rows)), field_bytes(DEFAULT)
    for n, (t, r) in enumerate(rows):
        bits = [b for b in ORDER if r[b] != last[b] or (not n and b in moving)]
        todo = told.get(t, ())
        out += struct.pack("<HBBI", t, len(todo), 0, sum(bits)) + b"".join([r[b] for b in bits] + list(todo))
        last = r
    return out


def found(want, show, times):
    n = len(want)
    show = np.where((want["u"] == 0) | (want["v"] == 0), 0, show)  # no size yet shows nothing
    if not (show == 1).any():
        return None
    for order in (range(1, n), range(n - 2, -1, -1)):
        for t in order:
            if show[t] < 0:
                show[t] = show[t - order.step]
    s = want.copy()
    s["b"] = s["b"] & ~np.uint32(SLIDES) | np.uint32(HIDDEN | WIDE)
    first = int(np.argmax(show == 1))
    s[:first] = s[first]
    s = s[np.maximum.accumulate(np.where(show != 0, np.arange(n), 0))]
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
    at = sorted(marks | set((np.flatnonzero(~same) + 1).tolist()))
    return keys_at(at, s[at])


def pictures(r, n):
    """n sprites that mostly stay as they are, and slide now and then."""
    s = np.empty(n, SPRITE)
    s[:] = DEFAULT
    for f in ("x", "y", "u", "du", "cx", "sx", "rot", "b"):
        for _ in range(r.integers(3)):
            at = r.integers(n)
            s[f][at:at + r.integers(1, n)] = 0x200 if f == "b" else r.integers(-3, 300) if f != "u" else r.integers(0, 3)
    for f, k in (("color", 3), ("m", 1), ("m", 5)):
        if r.integers(2):
            a, b = np.sort(r.choice(n, 2, replace=False))
            s[f][a:b, k] = np.linspace(r.integers(256), r.integers(256), b - a, endpoint=False).astype("u1")
    return s


class Tracks(unittest.TestCase):
    def test_written_and_read(self):
        r = np.random.default_rng(1)
        for _ in range(400):
            n = int(r.integers(1, 30))
            keys = keys_at(np.sort(r.choice(900, n, replace=False)), pictures(r, max(n, 2))[:n])
            told = {int(t): [bytes([3, q, 0, 0]) + bytes(4 * q) for q in range(r.integers(1, 4))]
                    for t in keys["time"] if not r.integers(4)}
            blob = write_track(keys, told=told)
            self.assertEqual(blob, written(keys, told))
            back = read_track(b"\0" + blob, 1, 0, len(blob) + 1)
            self.assertEqual(back.tobytes(), decode(b"\0" + blob, 1, 0, len(blob) + 1)[1])
            for f in SPRITE.names:
                self.assertTrue((back["s"][f] == keys["s"][f]).all(), f)

    def test_fewest_keys(self):
        r, some = np.random.default_rng(2), Counter()
        for _ in range(600):
            n = int(r.integers(2, 60))
            want, show = pictures(r, n), np.repeat(r.choice([1, 1, 0, -1], n), r.integers(1, 9))[:n]
            times = np.unique(np.append(r.integers(0, n + 5, 4), 0)).tolist()
            keys, model = keys_of(want, show, times), found(want, show, times)
            some[model is None] += 1
            if model is None:
                self.assertIsNone(keys)
                continue
            some["slides"] += bool((model["s"]["b"] & SLIDES).any())
            self.assertEqual(keys.dtype, KEYS)
            self.assertEqual(keys.tobytes(), model.tobytes())
        self.assertGreater(min(some[k] for k in (True, False, "slides")), 10)

    def test_lean(self):
        r, saved = np.random.default_rng(3), 0
        for _ in range(300):
            n = int(r.integers(2, 40))
            blob = b"\0" + written(keys_at(np.arange(n), pictures(r, n)), {})
            keys = read_track(blob, 1, 0, len(blob))
            left = np.ones(n, bool)
            for k in range(1, n):
                a, b = keys["s"][k - 1:k + 1]
                left[k] = int(a["b"]) & SLIDES or field_bytes(a) != field_bytes(b)
            new = lean(blob, 1)
            self.assertEqual(new, min(blob, b"\0" + written(keys[left], {}), key=len))
            saved += len(new) < len(blob)
        self.assertGreater(saved, 10)

    def test_refuses(self):
        blob = b"\0" + write_track(keys_at([0, 4], np.array([DEFAULT, DEFAULT], SPRITE)))
        for bad in (blob[:-4], blob[:2] + b"\3" + blob[3:], blob[:7] + b"\1" + blob[8:]):
            with self.assertRaises(ValueError):
                read_track(bad, 1, 0, len(bad))
        large = keys_at([0], np.array([DEFAULT], SPRITE))
        large["s"]["sx"] = 40000
        with self.assertRaises(ValueError):
            write_track(large)


if __name__ == "__main__":
    unittest.main()
