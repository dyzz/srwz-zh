"""The checker sees what is broken and is quiet about what is mended."""
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import check_wide_picture
from check_wide_picture import Checker, listed
from probe_wide_check import probe
from wide_cases import CASES, Case


class Check(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.checker = Checker(cls.tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def found(self, n, case=None, drawn=True):
        """{(kind, bank, sequence, margin): x} in TWP n, baked as listed or by
        this case, or without what is drawn by hand."""
        with patch.dict(CASES, {("TWP", n): case} if case else {}), patch.object(
                self.checker, "drawn", self.checker.drawn if drawn else {}):
            self.checker.start("TWP", n)
            data = self.checker.bake("TWP", n)[0]
        return {(r[0], r[1], r[2], r[5]): r[-1] for r in self.checker.check("TWP", n, data)}

    def test_cut(self):
        cut = ("end", 2, 0, "right")
        self.assertIn(cut, self.found(464, Case()))
        self.assertNotIn(cut, self.found(464))

    def test_short_of_the_border(self):
        """A picture of 16:9's own that ends inside 4:3, at x -299."""
        cut = ("end", 2, 0, "left")
        found = self.found(116, Case(trim=True))
        self.assertIn(cut, found)
        self.assertLess(abs(found[cut]), 320)

    def test_piece_of_a_line(self):
        """An arm that stops at the border, 40 rows of the 176 that the line has."""
        found = self.found(581, drawn=False)
        self.assertIn(("part", 2, 0, "right"), found)
        self.assertNotIn(("part", 2, 0, "left"), found)

    def test_made(self):
        """A picture on its side that stops in the middle; one that ends at the border with nothing past it."""
        with patch.object(check_wide_picture, "checker", self.checker, create=True):
            for n, seed in ((116, 21), (1084, 5)):
                with self.subTest(n=n):
                    self.checker.start("TWP", n)
                    self.assertTrue(probe("TWP", n, seed, self.checker.bake("TWP", n)[0])[-1])

    def test_list(self):
        self.assertEqual(set(listed().values()), {"art", "fault"})


if __name__ == "__main__":
    unittest.main()
