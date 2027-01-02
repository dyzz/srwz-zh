import struct
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import numpy as np
from PIL import Image
sys.path.insert(0, str(ROOT / "tools/widescreen"))
import build
from widescreen import check_event_art, gallery_data as G

WHITE = b"\x80" * 16
CLEAR = G.pack(b"\x02\0\0\0", (-336, -140, 336, -140, 336, 140, -336, 140), WHITE, (0, 0, 8, 8), b"\x44\x80\0\0")
ART = (0, 0, 64, 64)


def box(x0, x1, y0, y1, head, uv, end=b"\x44\x80\0\0", rgb=WHITE):
    return G.pack(bytes((head, 0, 0, 0)), (x0, y0, x1, y0, x1, y1, x0, y1), rgb, uv, end)


def chunk(frames):
    """An effect with one 8-bit picture of 128x128: noise at ART, flat at the right of it."""
    index = np.zeros((128, 128), np.uint8)
    index[:64, :64] = np.random.default_rng(1).integers(1, 255, (64, 64))
    index[:64, 64:80] = 255
    raw = np.zeros(128 * 128, np.uint8)
    raw[G.texels8(128, 128)] = index
    clut = np.repeat(np.arange(256, dtype=np.uint8)[:, None], 4, 1)
    clut[:, 3] = 128
    picture = struct.pack("<IIIHHBBBBHH", 48 + 1024 + len(raw), 1024, len(raw), 48, 256, 0, 1, 3, 5, 128, 128)
    texture = b"TIM2\x04\0" + struct.pack("<H8x", 1) + picture.ljust(48, b"\0") + raw.tobytes() + clut.tobytes()
    source = struct.pack("<I", len(frames) | 0x1D << 24)
    return G._pack_records([struct.pack("<I12x", 2), G.encode_animation(frames, source), texture])


def spans(quads):
    return [(q.x0, q.x1) for q in map(G.Quad, quads)]


class GalleryDataTests(unittest.TestCase):
    def frame(self, x=240):
        return [CLEAR, box(-x, x, -80, 80, 8, (64, 0, 16, 64)), box(-x, x, -80, 80, 0x18, (64, 0, 16, 64)),
                box(-x, x, -80, 80, 0x19, ART), box(-10, 10, 0, 20, 0x19, ART)]

    def test_animation_round_trip(self):
        frames = [self.frame(), [], self.frame(200)]
        data = G.encode_animation(frames, struct.pack("<I", 3 | 0x1D << 24))
        total, offsets, quads = G.decode(data)
        self.assertEqual((total, offsets[:4]), (3, (0, 5, 5, 10)))
        self.assertEqual(quads, sum(frames, []))

    def test_frame_and_layers_reach_the_wide_edge(self):
        effect = G.Effect(999, chunk([self.frame()] * 2))
        clear, mask, flat, *art, unit = effect.wide_frame(0)
        self.assertEqual(clear, CLEAR)
        self.assertEqual(spans([mask]), [(-320, 320)])
        self.assertLessEqual(spans([flat])[0][0], -320)
        parts = spans(art)
        self.assertLessEqual(parts[0][0], -320)
        self.assertGreaterEqual(parts[-1][1], 320)
        for (_, a), (b, _) in zip(parts, parts[1:]):
            self.assertEqual(a, b)
        self.assertEqual(unit, self.frame()[4])
        middle = G.Quad(art[1])  # keeps its size
        self.assertAlmostEqual((middle.x1 - middle.x0) / middle.uv[2], 480 / 64, delta=.1)

    def test_turned_picture_keeps_its_proportions(self):
        turned = G.pack(b"\x0b\0\0\0", (-330, -150, 330, -90, 318, 150, -342, 90), WHITE, ART, b"\x44\x80\0\0")
        parts = list(map(G.Quad, G.Effect(999, chunk([[CLEAR, turned]] * 2)).wide_frame(0)))[1:]
        self.assertLessEqual(min(q.x0 for q in parts), -427)
        self.assertGreaterEqual(max(q.x1 for q in parts), 427)
        middle = max(parts, key=lambda q: q.uv[2])
        self.assertAlmostEqual((middle.xy[2] - middle.xy[0]) / middle.uv[2], 660 / 64, delta=.1)
        self.assertAlmostEqual((middle.xy[3] - middle.xy[1]) / middle.uv[2], 60 / 64, delta=.1)

    def test_window_waits_outside_the_wide_screen(self):
        frames = [[CLEAR, box(x, x + 100, -80, 80, 8, (64, 0, 16, 64)), box(x, x + 100, -80, 80, 0x19, ART)]
                  for x in (280, 372, 372, 372, 372)]
        with unittest.mock.patch.dict(G.OPTIONS, {999: {"inset": G.ALL}}):
            effect = G.Effect(999, chunk(frames))
            out = [spans(effect.wide_frame(clock)) for clock in range(5)]
        self.assertEqual([o[1][0] for o in out], [280, 392, 412, 432, 434])
        self.assertEqual([o[2] for o in out], [o[1] for o in out])

    def test_drawn_sides(self):
        native = chunk([self.frame()])
        with tempfile.TemporaryDirectory() as folder, unittest.mock.patch.object(G, "ART", ((999, "a", 0, 0, ART),)):
            extra = G.Effect(999, native).canvas((0, 0, ART))
            drawing = np.full((64, 64 + 2 * extra, 4), (30, 30, 30, 255), np.uint8)
            drawing[:, -extra:, :3] = 90
            Image.fromarray(drawing).save(Path(folder) / "999-a.png")
            effect = G.Effect(999, native, folder)
            *_, art, left, right, unit = effect.wide_frame(0)
            self.assertEqual(art, self.frame()[3])  # the picture itself is untouched
            for quad, color, edge in ((left, 30, 0), (right, 90, 1)):
                quad = G.Quad(quad)
                self.assertTrue((effect.image(quad.end, quad.uv)[..., 0] == color).all())
                self.assertEqual((quad.x1, quad.x0)[edge], (-240, 240)[edge])
                self.assertGreaterEqual(abs((quad.x0, quad.x1)[edge]), 320)
            again = G.Effect(999, effect.wide_chunk())
            self.assertTrue((again.image(b"\x44\x80\0\0", ART) == G.Effect(999, native).image(b"\x44\x80\0\0", ART)).all())
            original = G.Effect(999, native)
            row, = check_event_art.drawings(original, effect, again)
            self.assertEqual(row[1], "999-a")
            self.assertEqual(row[-4:], (0, 0, 0, 0))
            with self.assertRaisesRegex(ValueError, "missing event drawing"):
                list(check_event_art.drawings(original, original, again))
            again.image(b"\x44\x80\0\0", ART)[0, 0, 0] ^= 1
            with self.assertRaisesRegex(ValueError, "original event picture changed"):
                list(check_event_art.drawings(original, effect, again))
            drawing[:, :extra] = (255, 0, 255, 255)
            Image.fromarray(drawing).save(Path(folder) / "999-a.png")
            with self.assertRaisesRegex(ValueError, "magenta"):
                G.Effect(999, native, folder)

    def test_empty_parts_of_a_drawing_are_transparent(self):
        """A palette without a transparent entry gives up the one that is missed least."""
        native = chunk([self.frame()])
        with tempfile.TemporaryDirectory() as folder, unittest.mock.patch.object(G, "ART", ((999, "a", 0, 0, ART),)):
            extra = G.Effect(999, native).canvas((0, 0, ART))
            drawing = np.full((64, 64 + 2 * extra, 4), (90, 90, 90, 255), np.uint8)
            drawing[:32, :extra] = drawing[:32, -extra:] = 0
            Image.fromarray(drawing).save(Path(folder) / "999-a.png")
            effect = G.Effect(999, G.Effect(999, native, folder).wide_chunk())
            *_, left, right, _ = map(G.Quad, effect.native[slice(*effect.offsets[:2])])
            for quad in (left, right):
                alpha = effect.image(quad.end, quad.uv)[..., 3]
                self.assertEqual({0, 128}, set(np.unique(alpha)))
            before, after = (e.image(b"\x44\x80\0\0", ART).astype(int) for e in (G.Effect(999, native), effect))
            self.assertLessEqual(abs(before - after).max(), 1)

    def test_every_language_gets_the_wide_chunks(self):
        sectors = [bytes([n]) * 2048 for n in range(8)]
        sectors[2] = sectors[5] = b"pictures".ljust(2048, b"\1")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "disc"
            path.write_bytes(b"".join(sectors))
            disc = unittest.mock.Mock(path=path, m={"A": unittest.mock.Mock(size=2000, extent_lba=2)})
            disc.vmap.return_value = {"A": (7, 2, 0)}
            patches = [unittest.mock.Mock(row=lambda key, at=at: at and (key, at)) for at in (5, None)]
            data, places = build.language_copies(disc, patches, "A", b"added", [b"pictures"])
            self.assertEqual(places, {2: (0, 1), 5: (1, 1)})
            for first, _ in places.values():
                self.assertEqual(data[first * 2048:][:2005], sectors[2][:2000] + b"added")
            with self.assertRaisesRegex(ValueError, "own pictures"):
                build.language_copies(disc, patches, "A", b"added", [b"missing"])

    def test_textures_are_written_back_where_they_are_read(self):
        for size in ((512, 256), (256, 256), (512, 512)):
            for table in (G.texels4, G.texels8):
                places = table(*size)
                self.assertEqual(len(np.unique(places)), size[0] * size[1])


if __name__ == "__main__":
    unittest.main()
