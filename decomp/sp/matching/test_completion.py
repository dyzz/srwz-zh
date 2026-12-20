"""Activity, bytes and behavioral evidence are different units of progress."""

import copy
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import choice_build
import choice_record
import completion as cp
import match
import service_inventory as si


class CompletionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.setup = choice_record.report()
        cls.code = match.rows(match.HERE / "baseline.tsv")
        cls.functions = [
            dict(pc=r["address"], src="matching/" + r["unit"] + ".c") for r in cls.code
        ]
        cls.totals = cp.report(cls.setup, cls.code, cls.functions)
        cls.inventory = match.rows(si.P / si.F)

    def test_denominators(self):
        for k, modes in self.totals.items():
            is_sp = k == "sp"
            self.assertEqual(
                modes["main"]["match"], [525, 164316] if is_sp else [507, 162076]
            )
            self.assertEqual(
                modes["shared"]["total"], [81, 25120] if is_sp else [80, 24772]
            )
            self.assertEqual(
                modes["all"]["total"], [606, 189436] if is_sp else [587, 186848]
            )
            for counts in modes.values():
                for unit in (0, 1):
                    self.assertEqual(
                        counts["total"][unit], sum(counts[s][unit] for s in cp.STATES)
                    )
            for field in ("total", *cp.STATES):
                for unit in (0, 1):
                    self.assertEqual(
                        modes["all"][field][unit],
                        sum(modes[m][field][unit] for m in ("main", "shared")),
                    )

    def test_sp_legacy_matches_by_pc(self):
        matched = [
            (r["edition"], r["symbol"], r["alias"])
            for r in self.setup["services"]
            if "alias" in r
        ]
        self.assertEqual(
            matched,
            [
                ("sp", "mark_text_dirty", "mark_text_dirty"),
                ("sp", "play_demo_sound", "restart_music"),
                ("sp", "bank_pending", "music_busy"),
            ],
        )
        self.assertEqual(self.totals["sp"]["shared"]["match"], [3, 624])
        self.assertEqual(self.totals["sp"]["all"]["pending"], [78, 24496])
        self.assertEqual(self.totals["original"]["all"]["pending"], [80, 24772])

    def test_no_credit_for_name_or_partial_trace(self):
        r = self.inventory[0]
        self.assertEqual(cp.classify(r, None, None), dict(status="pending"))
        self.assertEqual(
            cp.counts([dict(size=12, status="equivalent")])["equivalent"], [1, 12]
        )
        with self.assertRaises(ValueError):
            cp.counts([dict(size=12, status="traced")])
        with self.assertRaises(ValueError):
            cp.index([r, dict(r, symbol="renamed")])
        with self.assertRaises(ValueError):
            cp.annotate(self.setup["services"][:-1], self.inventory, {}, {})

    def test_match_must_be_whole_and_unchanged(self):
        f = next(
            r
            for r in self.inventory
            if r["symbol"] == "bank_pending" and r["edition"] == "sp"
        )
        old = next(r for r in self.code if r["address"] == f["address"])
        good = dict(old, src="matching/music_busy.c")
        self.assertEqual(cp.classify(f, good, dict(stale=True))["status"], "match")
        for field in (
            "original_sha256",
            "compiled_sha256",
            "size",
            "compiled",
            "status",
            "first_difference",
        ):
            with self.assertRaisesRegex(ValueError, "conflicting"):
                cp.classify(f, dict(good, **{field: "?"}), None)

    def test_equivalence_requires_both_inputs(self):
        r = self.inventory[0]
        proof = dict(original_sha256=r["original_sha256"], src="x.c", proof="case.md")
        with (
            TemporaryDirectory() as folder,
            patch.object(cp, "P", Path(folder)),
            patch.object(match, "HERE", Path(folder) / "sp/matching"),
        ):
            for k in ("src", "proof"):
                path = Path(folder) / proof[k]
                path.write_text("synthetic test " + k)
                proof[k + "_sha256"] = cp.digest(path.read_bytes())
            self.assertEqual(cp.classify(r, None, proof)["status"], "equivalent")
            for k in ("src_sha256", "proof_sha256", "original_sha256"):
                with self.assertRaises(ValueError):
                    cp.classify(r, None, dict(proof, **{k: "0" * 64}))
            with self.assertRaises(ValueError):
                cp.classify(
                    r, None, dict(proof, proof="x.c", proof_sha256=proof["src_sha256"])
                )

    def test_missing_duplicate_or_overlapping_entry(self):
        data = copy.deepcopy(self.setup)
        key = "sp"
        layout = choice_build.settings(key)[0]
        services = data["services"]

        def total():
            cp.coverage(key, data["versions"][key], services, layout)

        services.pop()
        with self.assertRaisesRegex(ValueError, "denominator"):
            total()
        layout[0]["address"] = layout[1]["address"]
        with self.assertRaisesRegex(ValueError, "overlapping"):
            total()

    def test_extent_includes_both_returns_and_delay_slots(self):
        base = si.cg.BASE
        code = struct.pack(
            "<8I", 0x10800003, 0, 0x03E00008, 0, 0x24020001, 0x03E00008, 0x24420001, 0
        )
        self.assertEqual(si.extent(code, base, base + len(code)), (28, 2, 0))
        with self.assertRaisesRegex(ValueError, "no exit"):
            si.extent(code, base, base + 24)
        with self.assertRaisesRegex(ValueError, "branch leaves"):
            si.extent(code, base, base + 16)
