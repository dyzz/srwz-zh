"""Keep original pictures live when native 0x19 records reference them."""
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from special_disc.event_gallery import subtitles


def texture(count, bits, colors):
    result = bytearray(struct.pack('<4sBBH8x', b'TIM2', 4, 0, count))
    for index in range(count):
        pixels = bytes([index + 1]) * (16 * 16 * bits // 8)
        palette = bytes((n % 251 for n in range(colors * 4))) if index == 0 else b''
        header = struct.pack('<IIIHHBBBBHHQQII', 48 + len(pixels) + len(palette),
                             len(palette), len(pixels), 48, colors if index == 0 else 0,
                             0, 1, 3, 5 if bits == 8 else 4, 16, 16, 0, 0, 0, 0)
        result += header + pixels + palette
    return bytes(result)


def quad(picture, bank, group):
    result = bytearray(48)
    result[0] = 0x19  # Live native draw form omitted by the old bit-1 filter.
    result[46] = bank if group == 0 else bank << 3
    result[47] = picture << 2 | group
    return bytes(result)


class CaptionTexturePreservationTests(unittest.TestCase):
    def test_live_draw_form_never_loses_picture_or_palette_to_captions(self):
        for picture_count in (2, 8):
            with self.subTest(pictures=picture_count), tempfile.TemporaryDirectory() as tmp:
                records = [b'', b'', texture(1, 4, 32), texture(picture_count, 8, 2048)]
                before = list(records)
                quads = [quad(i, i if picture_count == 8 else 0, 0)
                         for i in range(picture_count)] + [quad(0, 0, 1)]
                atlas = (512, 128, 40, bytearray(512 * 128), [(0, 0, 0, 0)] * 256)
                with patch.object(subtitles, '_atlas', return_value=atlas), \
                     patch.object(subtitles, 'write_rgba8_png'):
                    *_, receipt = subtitles._caption_texture(records, quads, [], Path('font'), Path(tmp))
                group = receipt['texture_group']
                self.assertEqual(receipt['picture'], picture_count if group == 0 else 1)
                self.assertEqual(receipt['palette_bank'], 1)
                for record_index in (2, 3):
                    old = subtitles.parse_tim2(before[record_index]).pictures
                    new = subtitles.parse_tim2(records[record_index]).pictures
                    for original, updated in zip(old, new):
                        self.assertEqual(
                            before[record_index][original.offset + original.header_size:
                                                 original.offset + original.header_size + original.image_size],
                            records[record_index][updated.offset + updated.header_size:
                                                  updated.offset + updated.header_size + updated.image_size])
                    owner, updated = old[0], new[0]
                    a = owner.offset + owner.header_size + owner.image_size
                    b = updated.offset + updated.header_size + updated.image_size
                    if record_index == 2:
                        for color in range(16):
                            at = subtitles._csm1_palette_offset(color) * 4
                            self.assertEqual(before[record_index][a + at:a + at + 4],
                                             records[record_index][b + at:b + at + 4])
                    else:
                        used = 8192 if picture_count == 8 else 1024
                        self.assertEqual(before[record_index][a:a + used],
                                         records[record_index][b:b + used])


class CaptionSamplingTests(unittest.TestCase):
    """2026-10-14: 1:1 native rows (V7) jitter in upscaled renderers; captions keep
    two texture rows per native row and the runtime filters them bilinearly."""

    def test_default_geometry_keeps_two_rows_per_native_row(self):
        self.assertEqual(subtitles.CAPTION_SCALE, (1, 1))
        self.assertEqual(subtitles.caption_geometry(), (508, 40))
        self.assertEqual(subtitles.atlas_width(), 512)
        rendered = bytes(508 * 40)
        with patch.object(subtitles, 'render_grayscale_text_mask', return_value=rendered) as render:
            mask = subtitles._native_text_mask('一', Path('font'))
        self.assertEqual(len(mask), 508 * 40)
        self.assertEqual(render.call_args.kwargs['width'], 508)
        self.assertEqual(render.call_args.kwargs['height'], 40)

    def test_wide_scale_box_filters_rows_to_the_texture(self):
        # (2, 1): drawn at 2x, then each texel averages two authoring rows.
        width, height = 1016, 80
        high = bytearray(width * height)
        for y in (20, 22):  # alternate thin strokes: both must contribute
            high[y * width + 200] = 255
        with patch.object(subtitles, 'render_grayscale_text_mask', return_value=bytes(high)):
            mask = subtitles._native_text_mask('一', Path('font'), scale=(2, 1))
        self.assertEqual(len(mask), 1016 * 40)
        self.assertEqual(mask[10 * 1016 + 200], 128)
        self.assertEqual(mask[11 * 1016 + 200], 128)
        self.assertEqual(sum(mask), 256)


class NativeCaptionTests(unittest.TestCase):
    def test_existing_effects_use_the_native_queue_without_a_texture_pass(self):
        from event_subtitles import native
        from special_disc.event_gallery.apply import HOOKS
        site, original, replacement = native.hook("sp")
        self.assertIn((site, (original,), (replacement,)), HOOKS)
        for pc, before, after in native.hooks("sp"):
            self.assertIn((pc, (before,), (after,)), HOOKS)
        # The late hooks preserve the background for 257, never draw subtitle quads.
        self.assertNotIn("DRAW_QUAD", native.FEEDBACK.read_text())
        self.assertIn("caption_backup:", native.FEEDBACK.read_text())
        self.assertNotIn("gallery_draw_caption", (ROOT / "tools/special_disc/event_gallery/runtime.S").read_text())

    def test_field_word_must_be_the_one_the_game_returns(self):
        from event_subtitles import native
        # FRAME_INFO of each executable: lui v0 / jr ra / addiu v0
        for edition, high, low in (("original", 0x40, 0xD320), ("best", 0x40, 0xDAA0), ("sp", 0x45, 0x7CF0)):
            code = struct.pack("<3I", 0x3C020000 | high, 0x03E00008, 0x24420000 | low)
            profile = dict(native.feedback_profile(edition))
            native.check_frame_parity(code, profile)
            profile["frame_parity"] += 16
            with self.assertRaises(ValueError):
                native.check_frame_parity(code, profile)

    def test_all_three_executables_link_their_own_native_text_and_preserve_the_timeline(self):
        import shutil
        from event_subtitles import apply, native
        if not shutil.which("mipsel-linux-gnu-as"):
            self.skipTest("requires PS2 binutils")
        for edition, (site, original, pool, style, draw, page) in native.PROFILES.items():
            with self.subTest(edition=edition):
                lines = apply.load_captions()
                if edition == "sp":
                    lines = [c for c in lines if not c.get("edition_extra")]
                self.assertEqual(len(lines), 37 if edition == "sp" else 38)
                self.assertEqual(len({c["effect"] for c in lines}), 12)
                payload = bytearray(0x6800)
                proof = native.install(payload, ROOT, edition, lines)
                native.verify(payload, 0, proof)
                start = page & 0xffff
                self.assertEqual(start, 0x5800 if edition == "sp" else 0)
                code = payload[start:start + 4096]
                for callee in (original, draw):
                    self.assertIn(struct.pack("<I", 0x0c000000 | callee >> 2), code)
                offset = code.index(struct.pack("<3H", 255, 270, 503))
                for cue in sorted(lines, key=lambda c: (c["effect"], c["start_frame"])):
                    effect, start, end, x, address = struct.unpack_from("<3HhI", code, offset)
                    self.assertEqual((effect, start, end), (cue["effect"], cue["start_frame"], cue["end_frame"]))
                    text = cue["chinese_draft"]
                    self.assertEqual(x, -(native.caption.width(text, edition) // 2))
                    pos = address - page
                    w, h = native.caption.CELL[edition]
                    self.assertEqual(code[pos:pos + 6], bytes([50, w, 51, h, 52, w]))
                    glyphs = code[pos + 6:pos + 6 + 2 * len(text)]
                    self.assertEqual(code[pos + 6 + len(glyphs):pos + 8 + len(glyphs)], bytes(2))
                    if effect in (267, 269) and "On!" in text:
                        self.assertTrue(glyphs.endswith("　Ｏｎ！".encode("cp932")))
                    offset += 12
                self.assertEqual(code[offset:offset + 4], bytes(4))
                payload[proof["offset"]] ^= 1
                with self.assertRaisesRegex(AssertionError, "readback drift"):
                    native.verify(payload, 0, proof)


if __name__ == '__main__':
    unittest.main()
