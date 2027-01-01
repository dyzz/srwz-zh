"""The count of nodes against what the emulator read. Needs the SP disc; no emulator."""
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

import scan_wide_units
import wide_nodes
from bake_wide_pieces import Baker
from script_assets import words
from wide_cases import CASES, Case
from wide_player import Library, media, tops
from wide_tracks import native


class Nodes(unittest.TestCase):
    def test_destroyed_unit(self):
        """TWP 564 destroys TRB 283: free nodes went below 0 in ARMSX2 (SP, 2026-12-27) with every piece there."""
        with TemporaryDirectory() as tmp:
            native(tmp)
            b = Baker(tmp)
            scan_wide_units.start(scan_wide_units.attackers(), tmp)
            self.assertEqual(wide_nodes.in_twp(564), 1260)
            with patch.dict(CASES, {("TWP", 564): Case()}):
                self.assertEqual(wide_nodes.nodes(b, "TWP", 564, b.bake("TWP", 564)[0]), (wide_nodes.NODES + 13, True))
            most, over = wide_nodes.nodes(b, "TWP", 564, b.bake("TWP", 564)[0])
            self.assertLessEqual(most, wide_nodes.NODES)
            self.assertFalse(over)

    def test_stage(self):
        """What the baked stages have more than the disc's, with the sky that they share."""
        with TemporaryDirectory() as tmp:
            native(tmp)
            b = Baker(tmp)

            def more(n, data, blocks):
                """The most that one sequence gained."""
                def counts(*file):
                    lib = Library(b.sc, [file])
                    return [wide_nodes.tracks(lib.seq(*key)) for key in tops(lib, True)]
                return max(new - old for old, new in zip(counts(*media("TRICMN", n)), counts(data, blocks), strict=True))
            table, sky = b.bake_common()
            o = words(table, 0, 5)
            sky = more(1, sky, [(11, o[0], o[1]), (9, o[1], o[2])])
            most = 0
            for n in (2, 3, 4):
                new = b.bake("TRICMN", n)[0]
                most = max(most, more(n, new, [(2, 0, len(new))]))
            self.assertEqual(sky + most, wide_nodes.STAGE)

    def test_centred_cutins(self):
        """At their own size two cut-ins fit only with their rays in one piece."""
        with TemporaryDirectory() as folder:
            baker = Baker(folder)
            for n in (72, 150):
                with self.subTest(n=n):
                    self.assertFalse(wide_nodes.nodes(baker, "TCI", n, baker.bake("TCI", n)[0])[1])
                    with patch.dict(CASES, {("TCI", n): Case()}):
                        self.assertTrue(wide_nodes.nodes(baker, "TCI", n, baker.bake("TCI", n)[0])[1])


if __name__ == "__main__":
    unittest.main()
