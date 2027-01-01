"""SP story cues are frame ranges in the retail effect clock."""

import csv
import hashlib
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from tools.event_subtitles import caption, sp_story as story
from tools.zh_hant.assemble_dual import Elf
from srwz.multilang_release import verify_sp_story


class StorySubtitleTests(unittest.TestCase):
    def test_reject_missing_overlapping_and_retimed_lines(self):
        lines = story.CUES.read_text().splitlines()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.tsv"
            for data in (lines[:-1], [lines[0], lines[1].replace("\t68\t", "\t71\t"), *lines[2:]],
                         [lines[0], lines[1].replace("\t10\t", "\t11\t"), *lines[2:]]):
                path.write_text("\n".join(data))
                with self.assertRaises(ValueError):
                    story.timeline(path)

    @unittest.skipUnless(shutil.which("mipsel-linux-gnu-as"), "requires PS2 binutils")
    def test_linked_cues_and_readback(self):
        patches = story.patches()
        code = patches[story.BASE][1]
        self.assertEqual(patches[story.SITE][1], struct.pack("<I", 0x0C000000 | story.BASE >> 2))
        pos = code.index(struct.pack("<4H", 260, 10, 68, 0))
        sc, tc = story.primary_codes(story.SC), story.primary_codes(story.TC)
        with story.CUES.open() as f:
            rows = list(csv.DictReader(f, delimiter="\t"))
        self.assertEqual(len(rows), 12)
        for row in rows:
            self.assertEqual(struct.unpack_from("<4H", code, pos),
                             (int(row["effect"]), int(row["start"]), int(row["end"]), 0))
            for i, (region, book) in enumerate((("zh", sc), ("tw", tc), ("hk", tc))):
                ptr, x = struct.unpack_from("<Ii", code, pos + 8 + 8 * i)
                expected = (bytes([50, 25, 51, 12, 52, 25])
                            + b"".join(book[c].to_bytes(2, "big") for c in row[region]) + bytes(2))
                offset = ptr - story.BASE
                self.assertEqual(code[offset:offset + len(expected)], expected)
                self.assertEqual(x, -(caption.width(row[region], "sp") // 2))
            pos += 32
        self.assertEqual(code[pos:pos + 4], bytes(4))
        elf = Mock(spec=Elf)
        elf.get.side_effect = lambda pc, size: patches[pc][1][:size]
        proof = {"edits": {hex(pc): {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                           for pc, (_, data) in patches.items()}}
        verify_sp_story(elf, proof)
        patches[story.SITE] = (None, bytes(4))
        with self.assertRaisesRegex(ValueError, "readback differs"):
            verify_sp_story(elf, proof)
