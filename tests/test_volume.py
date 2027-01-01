"""The volume settings: what they link to, and that they refuse a disc they do not know."""
import importlib.util
import json
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools")]
spec = importlib.util.spec_from_file_location("volume_build", ROOT / "tools/volume/build.py")
volume = importlib.util.module_from_spec(spec)
spec.loader.exec_module(volume)

PROGRAM = {name: 0x78DC00 + 16 * i for i, name in enumerate((
    "lang_hook", "setting", "panel", "pending", "disp", "wide_enabled", "card_format_status", "write_setting", "lang"))}


@unittest.skipUnless(shutil.which("mipsel-linux-gnu-as"), "needs MIPS binutils")
class Link(unittest.TestCase):
    def test_every_hook_has_its_code(self):
        for edition in volume.GAME:
            with tempfile.TemporaryDirectory() as folder:
                code, symbols = volume.link(edition, 0x7B0000, PROGRAM, [0, 1, 2, 10, 4, 5],
                                            [(33691, 33688), (5451, 5451)], Path(folder))
            for label in (*volume.CALLS[edition], *volume.JUMPS[edition], "merge", "boot"):
                self.assertTrue(0x7B0000 <= symbols[label] < 0x7B0000 + len(code), label)
            at = symbols["intermission_list"] - 0x7B0000
            self.assertEqual(code[at:at + 10], bytes([0, 1, 2, 10, 4, 5, 0x80, 0x81, 0x82, 12]))
            at = symbols["samples"] - 0x7B0000
            self.assertEqual(struct.unpack_from("<4H", code, at), (33691, 33688, 5451, 5451))
            at = symbols["levels"] - 0x7B0000
            self.assertEqual(code[at:at + 12], bytes([10, 0, 0, 0] * 3))        # the game's own volume


class Voices(unittest.TestCase):
    def table(self, folder, count=3):
        """The library's table with one list of four entries and 32 empty ones, and an archive of three lines."""
        table, memory = 0x400400, bytearray(0x600)
        struct.pack_into("<33I", memory, 0x404, 0x400010, *[0x400100] * 32)
        struct.pack_into("<13H", memory, 0x10, 7, 0, 2, 8, 0, 2, 9, 1, 1, 10, 1, 2, 0xFFFF)
        struct.pack_into("<H", memory, 0x100, 0xFFFF)
        elf = SimpleNamespace(get=lambda at, n: bytes(memory[at - 0x400000:at - 0x400000 + n]),
                              word=lambda at: struct.unpack_from("<I", memory, at - 0x400000)[0])
        path = Path(folder) / "disc"
        path.write_bytes((b"\2\0" + b"\x11" * 14) + (b"\2\1" + bytes(14)) + (b"\2\0" + b"\x22" * 14))
        directory = struct.pack("<3I6I", 36, 52, count, 16, 0, 16, 16, 16, 32)
        disc = SimpleNamespace(path=path, read=lambda name: directory,
                               m={"SOUND/CCC.MSB": SimpleNamespace(size=48, extent_lba=0)})
        return elf, disc, table

    def test_each_character_once_and_no_silent_line(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(volume.sample_voices(*self.table(folder)), [(0, 2), (2, 2)])

    def test_a_line_the_disc_lacks_is_refused(self):
        with tempfile.TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, "no voice line 2"):
            volume.sample_voices(*self.table(folder, count=2))


class Chain(unittest.TestCase):
    def test_every_edition_is_complete(self):
        self.assertEqual(set(volume.GAME), set(volume.HEAPS))
        for edition in volume.GAME:
            self.assertEqual(set(volume.GAME["original"]) - set(volume.GAME[edition]), set())
            for label, (function, sites) in volume.CALLS[edition].items():
                self.assertIn(function, volume.GAME[edition])
                self.assertEqual(len(sites), len(volume.CALLS["original"][label][1]), label)

    def test_a_disc_without_the_battles_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "a.iso"
            source.write_bytes(b"")
            source.with_suffix(".receipt.json").write_text(json.dumps({"edition": "original", "output": {}}))
            volume.dual.Disc, disc = lambda path: None, volume.dual.Disc
            try:
                with self.assertRaisesRegex(ValueError, "16:9 battles"):
                    volume.build("original", source, Path(folder) / "b.iso", Path(folder))
            finally:
                volume.dual.Disc = disc


if __name__ == "__main__":
    unittest.main()
