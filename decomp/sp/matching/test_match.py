import unittest

from match import checked, compare, spans


class MatchingTests(unittest.TestCase):
    def test_link_target_and_delay_slot(self):
        # Synthetic JAL and a delay slot. Neither word may be masked.
        code = bytes.fromhex("0100000c 00000000")
        self.assertEqual(compare(0x1000, code, 0x1000, code), ("MATCH", "-"))
        for i in range(len(code)):
            changed = bytearray(code)
            changed[i] ^= 1
            status, difference = compare(0x1000, code, 0x1000, changed)
            self.assertEqual(status, "DIFF")
            self.assertEqual(difference.split()[0], hex(0x1000 + i))

    def test_extent(self):
        code = bytes(8)
        for other in (bytes(4), bytes(12)):
            self.assertEqual(compare(0, code, 0, other)[0], "SIZE")
        self.assertEqual(compare(0, code, 4, code)[0], "ADDRESS")

    def test_wrong_revision(self):
        with self.assertRaises(ValueError):
            checked(b"wrong", "0" * 64, "test")

    def test_only_bridge_natural_alignment(self):
        rows = [
            {"address": "0x1000", "size": "12"},
            {"address": "0x1010", "size": "16"},
            {"address": "0x1020", "size": "8"},
            {"address": "0x1040", "size": "8"},
        ]
        self.assertEqual(spans(rows), [rows[:3], rows[3:]])
