import struct
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from widescreen import check_event_art as art, check_events as events


class EventPictures(unittest.TestCase):
    def test_parked_or_flashing_mask_on_either_side(self):
        def detect(xs, kind="mask"):
            scene = []
            for x in xs:
                if x is None:
                    scene.append([])
                    continue
                start = x if x > 0 else x - 100
                quad = SimpleNamespace(x0=start, x1=start + 100, y0=-80, y1=80, seg=0, key=2,
                                       rgb=b"\x80" * 16, kind=kind)
                scene.append([quad])
            return list(art.mask_edges(SimpleNamespace(scene=scene)))
        for sign in (-1, 1):
            self.assertFalse(detect([sign * x for x in [332, 352, 392, 412, 432, 434, 434]]))
            self.assertEqual(detect([sign * x for x in [352, 372, 372]]), [("hold", 1, sign * 372)])
            self.assertEqual(detect([sign * x for x in [435, 426, 435]]), [("flash", 1, sign * 426)])
            self.assertEqual(detect([None, sign * 426, None]), [("flash", 1, sign * 426)])
            self.assertEqual(detect([sign * 426]), [("flash", 0, sign * 426)])
            self.assertFalse(detect([sign * 426, sign * 406, sign * 213]))
        self.assertFalse(detect([350, 350], "frame"))
        self.assertFalse(detect([310, 310]))

    def test_read_transposed_side_and_reject_missing_rows(self):
        image = np.arange(2 * 3 * 4, dtype="u1").reshape(2, 3, 4)
        def read(tag, uv):
            self.assertEqual((tag, uv), (b"\x44\x80\0\x04", (10, 32, 3, 2)))
            return image
        def strip(side, rows=(5, 8), width=3):
            return art.strip(SimpleNamespace(image=read), b"\x44\x80\0\0",
                             [(4, 10, 32, 2, 5, 8, True, 2)], side, rows, width)
        np.testing.assert_array_equal(strip(0), image[[0, 1, 1]].transpose(1, 0, 2))
        np.testing.assert_array_equal(strip(1), image[[0, 0, 1]].transpose(1, 0, 2))
        with self.assertRaisesRegex(ValueError, "unfilled"):
            strip(1, (5, 9))
        with self.assertRaisesRegex(ValueError, "width"):
            strip(1, width=5)

    def test_seam_needs_opaque_rows(self):
        inner = np.full((4, 3, 4), 128, "u1")
        inner[0, 0, 3] = 0
        outer = np.zeros_like(inner)
        outer[1, 1, 3] = 128
        self.assertEqual(art.seam(inner, outer), 2)

    def test_seam_review_includes_actual_rows_and_pixels_on_both_sides(self):
        from hashlib import sha256
        inner = np.full((3, 5, 4), 128, "u1")
        outer = np.zeros_like(inner)
        outer[[0, 2], 1, 3] = 128
        digest = sha256(inner[1, :3].tobytes() + outer[1, :3].tobytes()).hexdigest()[:20]
        with patch.dict(art.JOINS, {("a", 0): ((8,), digest)}, clear=True):
            self.assertEqual(art.seam(inner, outer, name="a", first=7), 1)
            for name, side, first in (("b", 0, 7), ("a", 1, 7), ("a", 0, 8)):
                with self.assertRaisesRegex(ValueError, "unreviewed seam"):
                    art.seam(inner, outer, name=name, side=side, first=first)
            for image in (inner, outer):
                image[1, 0, 0] += 1
                with self.assertRaisesRegex(ValueError, "unreviewed seam"):
                    art.seam(inner, outer, name="a", first=7)
                image[1, 0, 0] -= 1

    def test_colour_tolerance_only_for_released_palette_entry(self):
        source = np.array([[21, 22, 23, 128], [21, 22, 24, 128]], dtype="u1")
        target = source.copy()
        target[1] = 0
        picture = SimpleNamespace(index=np.array([[0, 1, 0]], dtype="u1"))
        original = SimpleNamespace(picture=lambda _: picture, palette=lambda _: source)
        packed = SimpleNamespace(palette=lambda _: target)
        def allowed(mask):
            return art.cleared_colour(original, packed, b"", (0, 0, 3, 1), np.array([mask], bool))
        self.assertTrue(allowed([0, 1, 0]))
        self.assertFalse(allowed([1, 0, 0]))
        target[0, 0] += 1
        self.assertFalse(allowed([0, 1, 0]))


def executable(address, size):
    data = bytearray(128 + size)
    struct.pack_into("<I", data, 28, 52)
    struct.pack_into("<H", data, 44, 1)
    struct.pack_into("<8I", data, 52, 1, 128, address, 0, size, size, 0, 0)
    return events.Elf(data)


class EventReadback(unittest.TestCase):
    def setUp(self):
        self.page = page = events.native.PROFILES["original"][-1]
        self.elf = elf = executable(0x100000, page + 0x1000 - 0x100000)
        profile = events.native.feedback_profile("original")
        elf.put(profile["frame_info"], struct.pack("<3I", 0x3C020040, 0x03E00008, 0x2442D320))
        elf.put(page + 0x820, struct.pack("<3I", 0x3C080040, 0x8D08D320, 0x31080001))
        for site, _, word in events.native.hooks("original"):
            elf.putw(site, word)
        self.cue = (257, 10, 40, -12)
        elf.put(page + 0x54, struct.pack("<2I", 0x3C0E0079, 0x65CE0154))
        elf.put(page + 0x154, struct.pack("<3HhI", *self.cue, page + 0x320))
        elf.put(page + 0x320, bytes((50, 24, 51, 12, 52, 24, 0x81, 0x40, 0, 0)))

    def check(self):
        return events.captions(self.elf, "original", [self.cue])

    def test_backup_reads_the_actual_frame_info_word(self):
        self.assertEqual(self.check(), 1)
        self.elf.putw(self.page + 0x824, 0x8D08D330)
        with self.assertRaisesRegex(ValueError, "frame_parity"):
            self.check()

    def test_each_translation_has_its_own_width(self):
        cue = dict(effect=257, start_frame=10, end_frame=40)
        for word, x in (("一", -12), ("一二", -24)):
            self.assertEqual(events.timeline("original", [dict(cue, chinese_draft=word)]),
                             [(257, 10, 40, x)])

    def test_same_length_corruption_of_text_or_restore_code(self):
        page = self.elf.get(self.page, 0x1000)
        events.verify_caption_page(self.elf, "original", "tw", page)
        for offset, message in [(0x327, "text"), (0x950, "field backup")]:
            self.elf.put(self.page + offset, b"\x01")
            self.assertEqual(self.check(), 1)
            with self.assertRaisesRegex(ValueError, message):
                events.verify_caption_page(self.elf, "original", "tw", page)
            self.elf.put(self.page, page)

    def test_story_cues_call_sites_and_language_import(self):
        self.assertEqual(events.extra_captions("original", {}), {})
        sy = {"lang": 0x12345678}
        for edition, script in [("sp", events.sp_story), ("best", events.gainer)]:
            pc = script.BASE
            data = {pc: (bytes(4), b"ABCD"), pc + 8: (bytes(4), b"EFGH")}
            with patch.object(script, "patches", return_value=data) as build:
                expected = events.extra_captions(edition, sy)
            if edition == "best":
                build.assert_called_once_with(multilang=True, lang_id=sy["lang"])
            else:
                self.assertEqual(expected[script.LIMIT], b"\x78\x56\x34\x12")
            elf = executable(pc, 0x1000)
            for address, payload in expected.items():
                elf.put(address, payload)
            events.verify_extra_captions(elf, "hk", expected)
            for address, payload in expected.items():
                elf.put(address + 1, b"\0")
                with self.assertRaisesRegex(ValueError, f"hk: extra subtitles differ at {address + 1:#x}"):
                    events.verify_extra_captions(elf, "hk", expected)
                elf.put(address, payload)

    def test_stale_cues(self):
        for offset, data, reason in [
            (0x321, b"\x14", "size"),
            (0x15A, b"\xf6\xff", "centre"),
            (0x156, b"\0\0", "timing"),
            (0x15C, struct.pack("<I", self.page + 0x154), "pointer"),
            (0x160, b"\1", "tail"),
            (0x326, b"\0\0", "empty"),
            (0x326, b"\x81\x40" * 25, "unterminated"),
        ]:
            with self.subTest(offset=offset, reason=reason):
                old = self.elf.get(self.page + offset, len(data))
                self.elf.put(self.page + offset, data)
                with self.assertRaisesRegex(ValueError, reason):
                    self.check()
                self.elf.put(self.page + offset, old)

    def test_each_language_applies_its_own_writes_after_vmap_rows(self):
        body = struct.pack("<3I", 7, 8, 9)
        body += struct.pack("<2I", 0x1010, 1) + b"A\0\0\0"
        body += struct.pack("<2I", 0x1014, 4) + b"DATA"
        checksum = sum(struct.unpack("<9I", body)) & 0xFFFFFFFF
        head = struct.pack("<4s5I8x", b"ZHTP", 1, 1, 2, len(body), checksum)
        patch = events.build.LanguagePatch(23, head + body)
        raw = executable(0x1000, 64).b
        self.assertEqual(events.overlay(raw, patch).get(0x1010, 8), b"A\0\0\0DATA")
        self.assertEqual(events.overlay(raw, None).get(0x1010, 8), bytes(8))
