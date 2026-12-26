"""Animation-only closure, weapon lookup and ordinary battle replays."""

import csv
import json
import shutil
import struct
import unittest
from unittest.mock import patch

import animation_build
import choice_build
import choice_record
import choice_report
import match
import setup_replay
import setup_report


class ChoiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = choice_record.report()
        cls.sp = [dict(name=r["symbol"]) for r in animation_build.specs()[0]]
        paths = ("choices.csv", "map-setup.csv", "mainline.csv")

        def rows(name):
            with (match.ROOT / "docs/battle-wide-re1" / name).open() as f:
                return list(csv.DictReader(f))

        cls.rows = {name: rows(name) for name in paths}
        cls.base = setup_report.report(cls.rows.__getitem__, cls.sp)

    def test_exports(self):
        data = self.data
        for k, v in data["versions"].items():
            sp = k == "sp"
            self.assertEqual(
                (v["body"], v["text"], v["data"]),
                (164316, 167488, 4356) if sp else (162076, 165096, 4364),
            )
            m = v["mw"]
            self.assertEqual(
                (m["functions"], m["checked_bytes"], v["mutations"]),
                (525, 171844, 932) if sp else (507, 169460, 901),
            )
            self.assertEqual(
                (m["r26"], m["internal_r26"], v["external"]),
                (1610, 1379, 81) if sp else (1583, 1347, 80),
            )
            self.assertEqual(set(v["choices"]["helpers"]), choice_build.UNITS)
            self.assertEqual(
                v["choices"]["phases"],
                {"phase_wait": 1, "phase_prepare": 4, "phase_play": 1} if sp else {},
            )
            self.assertEqual((v["tables"], m["menu_sites"]), (24, 0))
            self.assertTrue(
                all((match.HERE.parent / f["src"]).is_file() for f in data["items"])
            )
        deps = {
            k: {r["symbol"] for r in data["services"] if r["edition"] == k}
            for k in choice_build.ED
        }
        self.assertEqual(deps["original"], deps["best"])
        self.assertEqual(deps["original"] | {"clear_channel"}, deps["sp"])
        self.assertEqual(data["shared"], dict(relocated=2, changed=1))

    def test_combinations(self):
        self.assertEqual(
            self.data["versions"]["original"]["models"][22], [281, 280, 280]
        )
        sp = self.data["versions"]["sp"]["models"]
        self.assertEqual(sp[22], [300, 299, 299])
        self.assertEqual(sp[35], [409, 414])
        start = struct.pack("<8h", 2, 3, 1, 0, 2, 3, 1, 0)
        end = struct.pack("<4h", -1, -1, -1, -1)
        sample = start + end + bytes(16)
        self.assertEqual(choice_record.members(sample), [[2, 2]])
        for broken in (sample[:-1], bytes(40), sample[:-1] + b"a", end + bytes(32)):
            with self.assertRaises(ValueError):
                choice_record.members(broken)

    @unittest.skipUnless(
        all(shutil.which(n) for n in ("clang", "wasm-ld", "node")), "requires wasm32"
    )
    def test_weapon_matrix(self):
        setup_replay.execute(setup_replay.weapon_cases(), choices=True)

    def report(self):
        with patch.object(choice_record, "report", return_value=self.data.copy()):
            return choice_report.report(self.rows.__getitem__, self.base, self.sp)

    def test_ordinary_inputs(self):
        summary = self.report()
        self.assertEqual(len(summary["runs"]), 16)
        self.assertEqual(len(summary["items"]), 21)
        self.assertEqual(len(summary["calls"]), 66)
        self.assertEqual(sum(r["services"] for r in summary["runs"]), 648)
        self.assertEqual(
            sum(r["counts"].get("choose_form", 0) for r in summary["runs"]), 8
        )
        self.assertEqual({r["side"] for r in summary["runs"]}, {0, 1})

    def test_reject_bad_comparisons(self):
        old = self.rows["choices.csv"][0]
        with (
            patch.dict(old, context_sha="f" * 64),
            self.assertRaisesRegex(ValueError, "context_sha"),
        ):
            self.report()
        last = self.rows["choices.csv"][-1]
        turns = json.loads(last["turns"])
        turns[0]["triple"] = 0
        with (
            patch.dict(last, turns=json.dumps(turns)),
            self.assertRaisesRegex(ValueError, "TRI weapon flag"),
        ):
            self.report()
        with (
            patch.dict(last, side="1"),
            self.assertRaisesRegex(ValueError, "playback mode"),
        ):
            self.report()
        with (
            patch.dict(self.rows["choices.csv"][2], helpers="[]"),
            self.assertRaisesRegex(ValueError, "weapon calls"),
        ):
            self.report()
