"""Best's three voice clips use independent 24 kHz playback clocks."""

import json
import shutil
import struct
import unittest
from unittest.mock import patch

from tools.event_subtitles import gainer


class GainerSubtitleTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("mipsel-linux-gnu-as"), "requires PS2 binutils")
    def test_payload(self):
        lines = [row.split("\t") for row in gainer.CUES.read_text().splitlines()]
        # Fixture codebook avoids depending on a generated work/ file.
        chars = sorted(set("".join(s for _, _, s in lines)))
        codes = {0x9001 + i: c for i, c in enumerate(chars)}
        with patch.object(gainer, "load_codebook", return_value=codes):
            edits = gainer.patches()
            tri = gainer.patches(multilang=True)[gainer.BASE][1]
        self.assertLessEqual(len(tri), 0x2800)
        self.check_table(tri, 0, lines, codes)
        ledger = (
            gainer.ROOT / "config/zh-hant/encoding/zh-release-font-assignments.json"
        )
        traditional = {
            int(row["code"], 16): row["character"]
            for row in json.loads(ledger.read_text())["primary_assignments"]
        }
        for lang, region in enumerate(("tw", "hk"), 1):
            path = gainer.CUES.with_name(f"best-gainer-{region}.tsv")
            rows = [row.split("\t") for row in path.read_text().splitlines()]
            self.assertEqual([row[:2] for row in lines], [row[:2] for row in rows])
            self.check_table(tri, lang, rows, traditional)
        before, data = edits[gainer.BASE]
        self.assertEqual(before, bytes(len(data)))
        self.assertLessEqual(len(data), 4096)
        self.assertEqual(data[0x300:0x308], bytes(8))
        self.check_table(data, 0, lines, codes)

    def check_table(self, data, lang, lines, codes):
        for clip, start, duration in zip(
            (31, 32, 33),
            struct.unpack_from("<3I", data, 0x308 + lang * 12),
            (2874, 1795, 567),
        ):
            offset = start - gainer.BASE
            previous = 0
            for c, ms, text in lines:
                if int(c) != clip:
                    continue
                self.assertEqual(previous, round(int(ms) * 60 / 1001))
                stop, x, ptr = struct.unpack_from("<HhI", data, offset)
                self.assertGreater(stop, previous)
                self.assertEqual(x, -10 * len(text))
                pos = ptr - gainer.BASE + 6
                self.assertEqual(
                    "".join(
                        codes[t[0]]
                        for t in struct.iter_unpack(
                            ">H", data[pos : pos + len(text) * 2]
                        )
                    ),
                    text,
                )
                self.assertEqual(
                    data[pos + len(text) * 2 : pos + len(text) * 2 + 2], bytes(2)
                )
                previous = stop
                offset += 8
            self.assertEqual(previous, duration)
            self.assertEqual(data[offset : offset + 8], bytes(8))
