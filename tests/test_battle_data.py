"""The battle package restores its members and refuses others."""
import json
import lzma
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/widescreen")]
import battle_data as data  # noqa: E402
from srwz import codec  # noqa: E402


@unittest.skipUnless(codec._rust_compressor_path().is_file(), "build the Rust codec first")
class PackageTests(unittest.TestCase):
    def setUp(self):
        rows = [b"%05d track of a battle script; " % (i * 7919 % 100_003) for i in range(900)]
        pictures = bytes(i * i >> 3 & 255 for i in range(4096))
        self.old = [b"".join(rows) + pictures, bytes(64)]
        self.new = [b"".join(rows[:300] + [b"one that is new "] + rows[300:]) + pictures, bytes(64)]
        self.pictures = len(pictures)
        ends = [0, len(self.new[0]), len(self.new[0]) + 64]
        literals = bytearray()
        member = data.difference("TRICMN", 0, self.old[0], self.new[0], literals)
        self.table = struct.pack("<3I", 0, len(self.old[0]), len(self.old[0]) + 64)
        index = {"TRICMN": {"segments": data.sha(self.table), "table": ends, "members": [member]}}
        head = json.dumps(index).encode()
        with tempfile.NamedTemporaryFile() as f:
            f.write(data.MAGIC + lzma.compress(len(head).to_bytes(4, "little") + head + literals))
            f.flush()
            self.package = data.Package(f.name)
        self.literals = len(literals)

    def test_patch(self):
        new, table, spans = self.package.patch("TRICMN", b"".join(self.old), self.table)
        self.assertEqual(new, b"".join(self.new))
        self.assertEqual(struct.unpack("<3I", table)[1], len(self.new[0]))
        self.assertTrue(spans)
        self.assertLess(self.literals, 100)

    def test_other_pictures_are_kept(self):
        at = len(self.old[0]) - 100
        old = self.old[0][:at] + bytes(100)
        new, *_ = self.package.patch("TRICMN", old + self.old[1], self.table)
        self.assertEqual(new, self.new[0][:-100] + bytes(100) + self.new[1])

    def test_another_script_is_refused(self):
        with self.assertRaises(ValueError):
            self.package.patch("TRICMN", b"X" + self.old[0][1:] + self.old[1], self.table)
        with self.assertRaises(ValueError):
            self.package.patch("TRICMN", b"".join(self.old), bytes(12))


if __name__ == "__main__":
    unittest.main()
