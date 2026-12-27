"""The table and the cutter that turn old whole-texture HD packs into region files."""

from collections import Counter
import csv
import gzip
from pathlib import Path
import struct
import sys
import tempfile
import unittest

try:
    from PIL import Image
except ImportError:
    raise unittest.SkipTest("Pillow is not installed")

TOOL = Path(__file__).resolve().parents[1] / "tools/hd_textures"
sys.path.insert(0, str(TOOL))
import check_names  # noqa: E402
import cut_pack  # noqa: E402
import pack_list  # noqa: E402

OLD = "00000000000000aa-00000000000000bb-00006253.png"  # 512x256
SMALL = "00000000000000aa-00000000000000bb-000048d3.png"  # 8x4


def row(**changes):
    return {"folder": "BA", "name": "1-bb-r4x2-00002253.png", "source": SMALL, "x": "2", "y": "1", "w": "4", "h": "2",
            "width": "8", "solid": "", **changes}


class CutPackTest(unittest.TestCase):
    def cut(self, rows, picture, edges=True):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            picture.save(d / OLD)
            (d / "BA-regions").mkdir()
            self.assertEqual(cut_pack.cut((d / OLD, rows, d, edges)), len(rows))
            return [Image.open(d / "BA-regions" / r["name"]).copy() for r in rows]

    def test_cuts_the_rectangle_at_the_scale_of_the_picture(self):
        im = Image.new("RGBA", (32, 16))
        im.putdata([(x, y, 0, 128) for y in range(16) for x in range(32)])
        part, = self.cut([row()], im)
        self.assertEqual(part.size, (16, 8))
        self.assertEqual(part.getpixel((0, 0)), (8, 4, 0, 128))
        self.assertEqual(part.getpixel((15, 7)), (23, 11, 0, 128))

    def test_stretches_a_picture_of_another_size(self):
        # As older versions did: the picture covers the whole 512x256 texture.
        im = Image.new("RGBA", (2944, 1440), (200, 0, 0, 128))
        im.paste((0, 0, 200, 128), (1472, 0, 2944, 1440))
        r = row(x="192", y="0", w="128", h="64", width="512", source=OLD)
        part, = self.cut([r], im)
        self.assertEqual(part.size, (768, 384))
        for x, want in ((300, (200, 0, 0, 128)), (470, (0, 0, 200, 128))):
            for a, b in zip(part.getpixel((x, 100)), want):
                self.assertAlmostEqual(a, b, delta=1)

    def test_pictures_with_a_palette_become_rgba(self):
        im = Image.new("RGBA", (2048, 1024), (9, 9, 9, 128))
        im.paste((0, 0, 0, 0), (0, 0, 1, 1024))
        im = im.quantize(4)
        self.assertEqual(im.mode, "P")
        whole = row(x="0", y="0", w="512", h="256", width="512", source=OLD, name="1-bb-00002253.png")
        part, all_of_it = self.cut([row(x="0", y="0", w="8", h="2", width="512", solid="3,0,0,0", source=OLD), whole], im)
        self.assertEqual((part.mode, all_of_it.mode), ("RGBA", "RGBA"))
        self.assertEqual(all_of_it.getpixel((0, 0))[3], 0)
        self.assertEqual(part.convert("RGBA").getpixel((0, 0))[3], 128)

    def test_mends_only_the_edges_the_game_has_opaque(self):
        im = Image.new("RGBA", (32, 16), (9, 9, 9, 128))
        for y in range(16):
            im.putpixel((8, y), (0, 0, 0, 40))  # the first column of the part
        r = row(solid="1,0,0,0")
        part, = self.cut([r], im)
        self.assertEqual([part.getpixel((0, y))[3] for y in range(8)], [128] * 4 + [40] * 4)
        part, = self.cut([r], im, edges=False)
        self.assertEqual(part.getpixel((0, 0))[3], 40)

    def test_mends_a_part_that_is_the_whole_picture(self):
        im = Image.new("RGBA", (32, 16), (9, 9, 9, 128))
        for y in range(16):
            im.putpixel((0, y), (0, 0, 0, 40))
        part, = self.cut([row(x="0", y="0", w="8", h="4", solid="f,0,0,0")], im)
        self.assertEqual({part.getpixel((0, y))[3] for y in range(16)}, {128})

    def test_takes_the_first_whole_texture_the_pack_has(self):
        rows = [row(source="missing.png"), row(), row(source="other.png")]
        self.assertEqual(cut_pack.choose(rows, {SMALL: 1, "other.png": 1}), [rows[1]])


class PicturesTest(unittest.TestCase):
    def test_of_one_name_the_largest_then_the_preferred_folder_counts(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for name, sizes in (("a.png", {"BA": 4, "maps": 8}), ("b.png", {"BA": 4, "BAC": 4}), ("c.png", {"BAC": 4})):
                for folder, size in sizes.items():
                    (d / folder).mkdir(exist_ok=True)
                    Image.new("RGBA", (size, 4)).save(d / folder / name)
            found, twice = cut_pack.pictures(d, [])
            self.assertEqual({n: p.parent.name for n, p in found.items()}, {"a.png": "maps", "b.png": "BA", "c.png": "BAC"})
            self.assertEqual(set(twice), {"a.png", "b.png"})
            found, _ = cut_pack.pictures(d, [], ["BAC"])
            self.assertEqual({n: p.parent.name for n, p in found.items()}, {"a.png": "maps", "b.png": "BAC", "c.png": "BAC"})


class NamesTest(unittest.TestCase):
    def test_reports_known_palettes_that_are_not_listed(self):
        count, left = check_names.compare({"1-bb-r4x2-00002253.png"}, {"bb"}, [
            "1-bb-r4x2-00002253.png", "2-bb-r4x2-00002253.png", "2-cc-00002253.png", "notes.png"])
        self.assertEqual(left, ["2-bb-r4x2-00002253.png"])
        self.assertEqual(dict(count), {"in the table": 1, "known palette, not in the table": 1, "other palette": 1})


class ListTest(unittest.TestCase):
    def test_says_what_becomes_of_each_picture(self):
        region, whole = row(name="1-bb-r4x2-00002253.png", source="aa-bb-1.png"), row(name="aa-bb-2.png", source="aa-bb-1.png")
        table = [region, whole, row(name="1-bb-r4x2-00002253.png", source="cc-bb-1.png")]
        wholes = [{"source": "aa-bb-1.png", "origin": "BTL/TWP.BIN 7"}, {"source": "cc-bb-1.png", "origin": "BTL/TWP.BIN 8"}]
        found = {n: Path("BA") / n for n in ("aa-bb-1.png", "cc-bb-1.png", "aa-dd-1.png", "ee-bb-1.png")}
        rows = {r[1]: (r[2], r[3], r[5]) for r in pack_list.listed(table, wholes, found)}
        self.assertEqual(rows, {
            "aa-bb-1.png": ("切分 + 整图改名", 2, "BTL/TWP.BIN 7"), "cc-bb-1.png": ("不需要", 0, "BTL/TWP.BIN 8"),
            "aa-dd-1.png": ("不能转", 0, ""), "ee-bb-1.png": ("不能转", 0, "")})


class BuildTest(unittest.TestCase):
    def setUp(self):
        try:
            import build_table
        except ImportError as e:
            self.skipTest(str(e))
        self.b = build_table

    def test_a_full_width_region_at_the_top_is_hashed_by_blocks(self):
        b, np = self.b, self.b.np
        a = np.arange(64 * 128, dtype=np.uint32).reshape(64, 128).astype(np.uint8)
        self.assertEqual(b.region_hash(a, 0, 0, 128, 40, 0), b.whole_hash(a[:48], 0))
        for x, y, w, h in ((0, 16, 128, 40), (0, 0, 64, 40), (0, 0, 128, 8)):
            self.assertEqual(b.region_hash(a, x, y, w, h, 0), b.xxh(a[y:y + h, x:x + w]))

    def test_reads_the_rectangles_of_a_story_effect(self):
        at, frames, pad = 64, 1, struct.pack
        quads = b"".join(pad("<12H", 0, *[0] * 8, 0, area, texture) for area, texture in ((1, 0), (0, 1), (1, 0)))
        colours, areas, states = bytes(16), pad("<8h", 0, 0, 8, 8, 16, 32, 64, 48), bytes(4)
        textures = pad("<2I", 0x04038044, 0x01988048)
        lists, offsets = b"", []
        body = pad("<3H", 0, 3, 0) + quads
        for part in (colours, areas, states, textures):
            offsets.append(20 + len(body + lists))
            lists += part
        chunk = pad("<2I", 5, at).ljust(at + 16, b"\0") + pad("<5I", 0x1d000000 | frames, *offsets) + body + lists + bytes(16)
        self.assertEqual(self.b.effect_rects(chunk), {(16, 32, 64, 48, 0, 1, 3, 0), (0, 0, 8, 8, 1, 0, 1, 3)})


class TableTest(unittest.TestCase):
    def test_every_rectangle_lies_in_its_texture(self):
        with gzip.open(TOOL / "conversion-table.tsv.gz", "rt", newline="") as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        self.assertGreater(len(rows), 150_000)
        self.assertEqual(len({(r["name"], r["source"]) for r in rows}), len(rows))
        with gzip.open(TOOL / "whole-textures.tsv.gz", "rt", newline="") as f:
            files = {r["source"]: int(r["files"]) for r in csv.DictReader(f, delimiter="\t")}
        self.assertEqual(files, Counter(r["source"] for r in rows))
        first = {}
        for r in rows:
            first.setdefault(r["name"], r)
        own = {r["name"] for r in rows if r["name"].split("-")[1] == r["source"].split("-")[1]}
        for name in own:
            self.assertEqual(first[name]["source"].split("-")[1], name.split("-")[1])
        for r in rows:
            x, y, w, h, width = (int(r[k]) for k in ("x", "y", "w", "h", "width"))
            bits, old = (int(r[k][-12:-4], 16) for k in ("name", "source"))
            size = 1 << (bits >> 6 & 15), 1 << (bits >> 10 & 15)
            self.assertEqual(old, bits | 0x4000, r)
            self.assertTrue(x >= 0 and y >= 0 and w > 0 and h > 0, r)
            # The intermission and the new game screens read one texel past their pictures.
            self.assertTrue(x + w <= size[0] and y + h <= size[1] or (w, h) == (size[0] + 1, size[1] + 1), r)


if __name__ == "__main__":
    unittest.main()
