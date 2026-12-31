"""Validate the SP descriptor without depending on a particular game image."""
from pathlib import Path
import re
import struct
from tempfile import TemporaryDirectory
import unittest

from baked_mainline import adapter, sp_address


class SpBootstrap(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def snapshot(self, flag=0x81DA44, wide=1, magic=b"SRWZAR01"):
        path = self.root / "init.mem"
        with path.open("wb") as f:
            f.truncate(0x2000000)
            f.seek(0x8C0000)
            f.write(struct.pack("<8sI", magic, flag))
            if 0 < flag < 0x2000000 - 4:
                f.seek(flag)
                f.write(struct.pack("<I", wide))
        return path

    def test_current_and_legacy_snapshots(self):
        for address in (0x81DA44, 0x81DA50, 0x81DA20):
            with self.subTest(address=address):
                snapshot = self.snapshot(address)
                self.assertEqual(sp_address(snapshot), address)
                self.assertEqual(sp_address(snapshot, address), address)

    def test_no_snapshot_legacy_only(self):
        self.assertEqual(sp_address(None), 0x81DA50)
        with self.assertRaisesRegex(ValueError, "sp-init"):
            sp_address(None, 0x81DA44)

    def test_mismatched_or_bad_descriptor(self):
        with self.assertRaisesRegex(ValueError, "descriptor"):
            sp_address(self.snapshot(), 0x81DA50)
        for bad in (dict(flag=0), dict(flag=0x81DA43), dict(flag=0x1FFFFFC),
                    dict(flag=0x2000000), dict(magic=b"SRWZAR02")):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "descriptor"):
                sp_address(self.snapshot(**bad))

    def test_bad_size_or_disabled(self):
        for state in (0, 2):
            with self.assertRaisesRegex(ValueError, "wide SP"):
                sp_address(self.snapshot(wide=state))
        snapshot = self.snapshot()
        with snapshot.open("r+b") as f:
            f.truncate(0x1FFFFFF)
        with self.assertRaisesRegex(ValueError, "32 MiB"):
            sp_address(snapshot)

    def test_sp_bridge_only_relocates_exported_pair(self):
        source = Path(__file__).resolve().parent
        output = self.root / "bridge"
        adapter(source, output, {0x81DA50: 0x81DA44, 0x81DA54: 0x81DA48}, mainline=False)
        # No stage pointer remapping, disc request shift or context resizing in SP.
        for path in output.iterdir():
            prior = (source / path.name).read_text()
            expected = re.sub(r"\b0x81da50\b", "0x81da44", prior, flags=re.I)
            expected = re.sub(r"\b0x81da54\b", "0x81da48", expected, flags=re.I)
            self.assertEqual(path.read_text(), expected, path.name)
        sim = (output / "sim.cpp").read_text()
        self.assertIn("0x81da44", sim)
        self.assertIn("0x81da48", sim)


if __name__ == "__main__":
    unittest.main()
