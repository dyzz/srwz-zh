"""The optional first-pass evidence must belong to the same execution."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from baked_edges import recorded, inspect
from baked_review import EDGE_LOGS, arguments, artifacts, intact, save_edges, start_edges, text_table


class EdgeCache(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for name in ("call.ctx", "routes.csv.gz", "roots.csv.gz", "stderr", "signature"):
            (self.folder / name).write_bytes(b"data")
        self.cfg = dict(format=23, ground=True, edge_cache=True, stride=0, textures=False)
        (self.folder / "ground").write_bytes(b"")
        text_table(self.folder / "ground")
        self.env = {}
        self.log = b"\n".join(marker for _, marker in EDGE_LOGS.values())

    def draw(self, footer=b"end,0,0,0\n"):
        start_edges(self.folder, self.env)
        for key, path in self.env.items():
            Path(path).write_bytes(footer if key == "SHADOW_OWNERS" else b"")

    def receipt(self, footer=b"end,0,0,0\n"):
        self.draw(footer)
        save_edges(self.folder, self.log)
        return dict(inputs=self.cfg, artifacts=artifacts(self.folder, self.cfg))

    def test_no_visible_pixels(self):
        row = self.receipt()
        self.assertTrue(intact(self.folder, row))
        marks, counts, actors, ground, releases = recorded(self.folder, row)
        self.assertEqual((marks, counts["submitted"], actors, ground, releases), ({}, 0, b"", b"", b""))

    def test_missing_or_stale_pass(self):
        self.draw()
        with self.assertRaisesRegex(ValueError, "trace"):
            save_edges(self.folder, b"offline shadow owners 1\n")
        start_edges(self.folder, self.env)
        self.assertTrue(all(not Path(p).exists() for p in self.env.values()))
        with self.assertRaisesRegex(ValueError, "trace"):
            save_edges(self.folder, self.log)

    def test_each_trace_is_required_and_digest_bound(self):
        row = self.receipt()
        for stem in ["ground", *(name for name, _ in EDGE_LOGS.values())]:
            path = self.folder / (stem + ".csv.gz")
            saved = path.read_bytes()
            path.unlink()
            self.assertFalse(intact(self.folder, row))
            path.write_bytes(saved + b"extra")
            self.assertFalse(intact(self.folder, row))
            with self.assertRaisesRegex(ValueError, "changed"):
                recorded(self.folder, row)
            path.write_bytes(saved)
        self.assertTrue(intact(self.folder, row))

    def test_truncation_with_matching_file_digest(self):
        row = self.receipt(b"end,1,1,1\n")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            recorded(self.folder, row)

    def test_forbid_other_aspect_and_exhaustive_shortcut(self):
        row = self.receipt()
        row["inputs"]["format"] = 0
        with self.assertRaisesRegex(ValueError, "wide ground"):
            recorded(self.folder, row)
        with self.assertRaisesRegex(ValueError, "exhaustive"):
            inspect([], {}, self.folder, (), row, fast=False, cached=self.folder)

    def test_optional_trace_does_not_invalidate_existing_receipts(self):
        self.cfg.pop("edge_cache")
        row = dict(inputs=self.cfg, artifacts=artifacts(self.folder, self.cfg))
        self.draw()
        save_edges(self.folder, self.log)
        self.assertTrue(intact(self.folder, row))
        with self.assertRaisesRegex(ValueError, "wide ground"):
            recorded(self.folder, row)

    def test_request_also_enables_the_ground_log(self):
        argv = ["review", "--edge-cache", "--inputs", "in", "--sim", "probe", "--media", "media", "--out", "out"]
        with patch("sys.argv", argv):
            args = arguments()
        self.assertTrue(args.edge_cache and args.ground)
