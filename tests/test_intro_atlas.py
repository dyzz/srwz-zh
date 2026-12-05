import base64
import json
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from srwz.intro_atlas import CONFIG, SIZE, SURFACES, apply_intro, logical, sha, stored  # noqa: E402


def cells_of(path):
    return json.loads((ROOT / path).read_text())['cells']


def synthetic_stock():
    """A decoded piece whose cells hold their frozen preimages and every other byte is a fixed pattern."""
    data = bytearray((i * 37 + 11) & 0xFF for i in range(SIZE))
    for cell in cells_of(CONFIG):
        plane = logical(bytes(data), cell['surface'])
        offset, sw, sh, _ = SURFACES[cell['surface']]
        x, y, w, h = cell['rect']
        before = zlib.decompress(base64.b64decode(cell['before_zlib_base64']))
        for i, v in zip((yy * sw + xx for yy in range(y, y + h) for xx in range(x, x + w)), before):
            plane[i] = v
        data[offset:offset + sw * sh // 2] = stored(plane, cell['surface'])
    return bytes(data)


class IntroAtlasTests(unittest.TestCase):
    def test_surfaces_round_trip(self):
        data = synthetic_stock()
        for surface, (offset, w, h, _) in SURFACES.items():
            self.assertEqual(stored(logical(data, surface), surface), data[offset:offset + w * h // 2])

    def test_only_cell_pixels_change_and_reverse_is_exact(self):
        data = synthetic_stock()
        out, report = apply_intro(data, ROOT)
        self.assertEqual(report['cells'], ['final-episode', 'episode-suffix'])
        touched = {s: set() for s in SURFACES}
        for cell in cells_of(CONFIG):
            x, y, w, h = cell['rect']
            sw = SURFACES[cell['surface']][1]
            touched[cell['surface']] |= {yy * sw + xx for yy in range(y, y + h) for xx in range(x, x + w)}
        for surface in SURFACES:
            a, b = logical(data, surface), logical(out, surface)
            self.assertTrue({i for i in range(len(a)) if a[i] != b[i]} <= touched[surface])
        spans = sorted((o, o + w * h // 2) for o, w, h, _ in SURFACES.values())
        outside = lambda d: b''.join([d[:spans[0][0]]] + [d[e:s] for (_, e), (s, _) in zip(spans, spans[1:])] + [d[spans[-1][1]:]])
        self.assertEqual(outside(out), outside(data))
        self.assertEqual(apply_intro(out, ROOT)[0], out)
        self.assertEqual(apply_intro(out, ROOT, reverse=True, strict=True)[0], data)
        with self.assertRaisesRegex(ValueError, 'preimage'):
            apply_intro(data, ROOT, strict=True)

    def test_drift_fails_closed(self):
        data = bytearray(synthetic_stock())
        cell = cells_of(CONFIG)[1]
        offset, sw, *_ = SURFACES[cell['surface']]
        x, y, *_ = cell['rect']
        data[offset + (y * sw + x + 4) // 2] ^= 0x33
        with self.assertRaisesRegex(ValueError, 'preimage'):
            apply_intro(bytes(data), ROOT)


class ConfigTests(unittest.TestCase):
    def test_simplified_redraws_hua_traditional_none(self):
        sc = json.loads((ROOT / CONFIG).read_text())
        tc = json.loads((ROOT / 'config/zh-hant/overlay' / CONFIG).read_text())
        self.assertEqual(sc['size'], SIZE)
        self.assertEqual([c['text']['sc'] for c in sc['cells']], ['最终话', '话'])
        self.assertEqual(tc['cells'], [])
        self.assertEqual(tc['pieces'], sc['pieces'])
        self.assertEqual(sc['pieces']['original'], sc['pieces']['best'])
        self.assertEqual((sc['pieces']['original']['group'], sc['pieces']['original']['index']), (8, 5))
        self.assertEqual((sc['pieces']['sp']['group'], sc['pieces']['sp']['index']), (9, 4))
        for c in sc['cells']:
            x, y, w, h = c['rect']
            after = zlib.decompress(base64.b64decode(c['after_zlib_base64']))
            self.assertEqual((len(after), sha(after)), (w * h, c['after_sha256']))
            self.assertTrue(set(after) <= set(range(16)) and 15 in after)

    def test_strip_hua_is_the_final_episode_hua(self):
        sc = json.loads((ROOT / CONFIG).read_text())
        big, strip = sc['cells']
        bx, by, bw, bh = big['rect']
        sx, sy, sw, sh = strip['rect']
        a = zlib.decompress(base64.b64decode(big['after_zlib_base64']))
        b = zlib.decompress(base64.b64decode(strip['after_zlib_base64']))
        # strip (x, y) = picture-0 (x - 264, y + 36)
        for yy in range(sh):
            for xx in range(sw):
                px, py = sx + xx - 264 - bx, sy + yy + 36 - by
                self.assertEqual(b[yy * sw + xx], a[py * bw + px])


if __name__ == '__main__':
    unittest.main()
