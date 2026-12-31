"""Coverage is by reachable group plus camera. Never count a request as a rendered shadow."""
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from baked_paths import Choice, paths
from baked_ground_paths import observed, requirements, supplemental, review


def animation(groups):
    offsets = [0]
    items = []
    for g in range(20):
        items.extend((s, 1) for s in groups.get(g, []))
        offsets.append(len(items))
    return SimpleNamespace(groups=offsets, items=items, table=[8 + i * 8 for i in range(14)])


def fixture(root, pairs, emitted):
    folder = root / str(len(list(root.iterdir())))
    folder.mkdir()
    row = dict(inputs=dict(ground=True), end=1, calls=len(pairs), groups=pairs, ground=len(emitted))
    (folder / "receipt.json").write_text(json.dumps(row))
    with gzip.open(folder / "roots.csv.gz", "wt") as stream:
        for n, (group, camera) in enumerate(pairs, 1):
            stream.write(f"{n},{group},{camera},5,-1,-1,32,3,24\n")
    with gzip.open(folder / "ground.csv.gz", "wt") as stream:
        for n, tag in emitted:
            stream.write(f"{n},{tag},130,128,140,22,0,0,1,1,1,1\n")
    return folder, row


class Terrain(TestCase):
    def test_same_offset_on_two_terrains_and_three_results(self):
        block = animation({0: [0], 1: [6], 2: [6], 3: [11], 5: [0], 6: [6]})
        shadow = {6: {48}, 11: {120}}
        options = requirements(block, paths(block), shadow)
        self.assertEqual({a.key for a in options}, {"m0r1", "m0r2", "m0r3"})
        already = {(6, 6), (2, 6), (3, 11)}
        self.assertEqual(supplemental(options, already, {(1, 6): 110}), [Choice("m0r1", 0, 1)])
        options = requirements(block, paths(block), shadow, range(4))
        self.assertEqual(options[Choice("m1r1", 1, 1)], {(6, 6)})
        self.assertFalse(supplemental(options, already | {(1, 6)}, {}))

    def test_shared_head_needs_one_probe_in_each_requested_terrain(self):
        block = animation({0: [0], 1: [6], 2: [7], 10: [0], 11: [6], 12: [7]})
        shadow = {0: {50}}
        options = requirements(block, paths(block), shadow, (0, 2))
        plan = supplemental(options, set(), {(0, 0): 13, (10, 0): 13})
        self.assertEqual([a.scene for a in plan], [0, 2])
        self.assertFalse(requirements(block, paths(block), {}, (0, 2)))

    def test_do_not_restore_a_disabled_outcome(self):
        block = animation({0: [0], 1: [6], 4: [9]})
        choices = {a: b for a, b in paths(block).items() if a.result != 4}
        self.assertFalse(requirements(block, choices, {9: {216}}))
        with self.assertRaises(ValueError):
            requirements(block, choices, {6: {216}}, (4,))

    @patch("baked_ground_paths.intact", return_value=True)
    def test_submitted_tracks_stay_separate(self, _):
        with TemporaryDirectory() as tmp:
            path, row = fixture(Path(tmp), [[6, 6], [1, 6]], [(2, 140), (1, 200)])
            reached, count = observed(path, row, {6: {140, 144}})
            self.assertEqual(reached, {(6, 6), (1, 6)})
            self.assertEqual(dict(count), {(1, 6, 140): 1})
            for edit in (dict(groups=[[1, 6]]), dict(ground=1), dict(end=0), dict(inputs={})):
                with self.assertRaises(ValueError):
                    observed(path, row | edit, {6: {140}})

    @patch("baked_ground_paths.intact", return_value=True)
    @patch("baked_ground_paths.shadow_tracks", return_value={6: {101, 102}})
    def test_a_result_override_can_be_redirected(self, _tracks, _intact):
        block = animation({1: [6], 6: [6]})
        with TemporaryDirectory() as tmp, patch("baked_ground_paths.scene_paths", return_value=(paths(block), set())):
            root = Path(tmp)
            original = {"main": fixture(root, [[6, 6]], [])}
            bad = review(bytes(192), block, (0,), original, lambda _: fixture(root, [[6, 6]], []))
            self.assertEqual(bad["missing"], [(1, 6)])
            good = review(bytes(192), block, (0,), original, lambda _: fixture(root, [[1, 6]], [(1, 101)]))
            self.assertEqual(good["submitted"], [[1, 6, 101, 1]])
            self.assertEqual(good["unsubmitted"], [[1, 6, 102]])
            self.assertFalse(good["missing"])

    def test_damaged_receipt_cannot_fill_a_hole(self):
        with TemporaryDirectory() as tmp:
            folder, row = fixture(Path(tmp), [[6, 6]], [])
            with self.assertRaises(ValueError):
                observed(folder, row, {6: {140}})
