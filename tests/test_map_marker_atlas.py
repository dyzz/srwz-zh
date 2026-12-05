import base64
import json
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from srwz.map_marker_atlas import CONFIG, HEADER, SIZE, apply_marker, sha  # noqa: E402


def cells_of(path):
    return json.loads((ROOT / path).read_text())['cells']


def synthetic_stock():
    """An atlas whose cells hold their frozen preimages and every other index is 5 (header = the pinned one is
    unknown here, so tests patch the header digest)."""
    doc = json.loads((ROOT / CONFIG).read_text())
    data = bytearray(b'H' * HEADER + bytes([0x55]) * 32768)
    for cell in doc['cells']:
        x, y, w, h = cell['rect']
        before = zlib.decompress(base64.b64decode(cell['before_zlib_base64']))
        for i, v in zip((yy * 256 + xx for yy in range(y, y + h) for xx in range(x, x + w)), before):
            o, s = HEADER + i // 2, i % 2 * 4
            data[o] = (data[o] & ~(15 << s)) | (v << s)
    return bytes(data), doc


class MapMarkerTests(unittest.TestCase):
    def setUp(self):
        import srwz.map_marker_atlas as m
        self.data, doc = synthetic_stock()
        original = m.load
        def load(root):
            raw, d = original(root)
            return raw, dict(d, header_sha256=sha(self.data[:HEADER]))
        m.load = load
        self.addCleanup(setattr, m, 'load', original)

    def test_only_cell_nibbles_change_and_reverse_is_exact(self):
        out, report = apply_marker(self.data, ROOT)
        self.assertEqual(report['cells'], ['support', 'ship-defense', 'carry'])
        owned = set()
        for cell in cells_of(CONFIG):
            x, y, w, h = cell['rect']
            owned |= {yy * 256 + xx for yy in range(y, y + h) for xx in range(x, x + w)}
        nib = lambda b: [v for byte in b[HEADER:] for v in (byte & 15, byte >> 4)]
        self.assertTrue({i for i, (a, b) in enumerate(zip(nib(self.data), nib(out))) if a != b} <= owned)
        self.assertEqual(out[:HEADER], self.data[:HEADER])
        self.assertEqual(apply_marker(out, ROOT)[0], out)
        self.assertEqual(apply_marker(out, ROOT, reverse=True, strict=True)[0], self.data)
        with self.assertRaisesRegex(ValueError, 'preimage'):
            apply_marker(self.data, ROOT, strict=True)

    def test_drift_fails_closed(self):
        bad = bytearray(self.data); bad[0] ^= 1
        with self.assertRaisesRegex(ValueError, 'palette'):
            apply_marker(bytes(bad), ROOT)
        x, y, *_ = cells_of(CONFIG)[0]['rect']
        bad = bytearray(self.data); bad[HEADER + (y * 256 + x) // 2] ^= 0x11
        with self.assertRaisesRegex(ValueError, 'preimage'):
            apply_marker(bytes(bad), ROOT)


class ConfigTests(unittest.TestCase):
    def test_simplified_redraws_three_words_traditional_none(self):
        sc = json.loads((ROOT / CONFIG).read_text())
        tc = json.loads((ROOT / 'config/zh-hant/overlay' / CONFIG).read_text())
        self.assertEqual(sc['size'], SIZE)
        self.assertEqual({c['text']['sc'] for c in sc['cells']}, {'援护', '舰防', '搭载'})
        self.assertEqual(tc['cells'], [])
        self.assertEqual({k: tc[k] for k in ('header_sha256', 'stock_sha256', 'chunks')},
                         {k: sc[k] for k in ('header_sha256', 'stock_sha256', 'chunks')})
        for c in sc['cells']:
            x, y, w, h = c['rect']
            after = zlib.decompress(base64.b64decode(c['after_zlib_base64']))
            self.assertEqual((len(after), sha(after)), (w * h, c['after_sha256']))
            self.assertTrue(set(after) <= set(range(16)) and 1 in after and 15 in after)

    def test_viewer_menu_update_is_simplified_only(self):
        rel = 'config/assets/special-disc/vt1-viewer-menu-update.json'
        sc = json.loads((ROOT / rel).read_text())
        tc = json.loads((ROOT / 'config/zh-hant/overlay' / rel).read_text())
        self.assertTrue(sc['enabled']); self.assertFalse(tc['enabled'])
        self.assertEqual(sc['chunk'], tc['chunk'], 53)
        self.assertNotEqual(sc['before'], sc['after'])

    def test_traditional_marker_loader_sites(self):
        sys.path.insert(0, str(ROOT / 'tools/zh_hant'))
        from editions import BEST, ORIGINAL
        for ed, table in ((ORIGINAL, 0x3F8680), (BEST, 0x3F8E00)):
            sites = ed.main['marker_loader']
            self.assertEqual(len(sites), 8)
            # the two index loads read the halfwords before the VT1 table: chunk 7 and chunk 8
            hw = [(table - 0x20 + 2 * k) & 0xFFFF for k in (5, 6)]
            self.assertEqual([sites[0][1] & 0xFFFF, sites[4][1] & 0xFFFF], hw)


if __name__ == '__main__':
    unittest.main()
