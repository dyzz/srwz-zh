import struct
import unittest
from pathlib import Path
import sys

import match
from record import checked_rows
from world_graph import ASSERTION, BASE, COMMIT, FIRST, WORLD_TABLE, stages

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from progress import PAGE_DATA, csvrows, render, report, runtime


class BattleTests(unittest.TestCase):
    def test_synthetic_switch_guards(self):
        text = bytearray(WORLD_TABLE - BASE + 204)
        for op in range(51):
            label = ASSERTION if op == 4 else FIRST + 16 * (op - int(op > 4))
            struct.pack_into("<I", text, WORLD_TABLE - BASE + 4 * op, label)
            if op == 4:
                continue
            struct.pack_into(
                "<4I",
                text,
                label - BASE,
                0x0C000000 | ((0x307F20 + op * 16) >> 2),
                0x0220202D,
                0x10000000 | ((COMMIT - label - 12) // 4),
                0,
            )
        self.assertEqual(len(stages(text)), 50)
        self.assertNotIn(4, stages(text))
        for addr in (
            FIRST,
            FIRST + 4,
            FIRST + 8,
            FIRST + 12,
            WORLD_TABLE + 16,
            WORLD_TABLE + 200,
        ):
            bad = text.copy()
            bad[addr - BASE] ^= 1
            with self.subTest(va=hex(addr)), self.assertRaises(ValueError):
                stages(bad)

    def test_historical_ledger_retained(self):
        spec = match.rows(match.BATTLE / "layout.tsv")
        results = match.rows(match.BATTLE / "baseline.tsv")
        checked_rows(spec, results, results)
        for key, val in [
            ("original_sha256", "ff" * 32),
            ("status", "DIFF"),
            ("compiled", "0"),
        ]:
            with self.subTest(field=key), self.assertRaises(ValueError):
                checked_rows(
                    spec, [dict(results[0], **{key: val}), *results[1:]], results
                )
        with self.assertRaises(ValueError):
            checked_rows(spec, results, results + [dict(results[-1], symbol="unknown")])

    def test_page_and_world_coverage(self):
        data = report()
        self.assertEqual(PAGE_DATA.read_text(), render())
        history = {
            h["step"]: (h["count"], h["size"], h["core"]) for h in data["history"]
        }
        self.assertEqual(history["RE1-A"], (30, 2176, 1300))
        self.assertEqual(history["RE1-B"], (183, 35796, 1300))
        self.assertEqual(history["RE1-C"], (226, 42916, 8420))
        self.assertEqual(history["RE1-D"], (278, 50324, 15828))
        first = {f["name"]: f["step"] for f in data["functions"]}
        at_d = [
            s for s in data["stages"] if s["symbol"] and first[s["symbol"]] <= "RE1-D"
        ]
        self.assertEqual(len(at_d), 36)
        self.assertEqual(sum(sum(s["hits"]) for s in at_d), 66667)
        sizes = {int(r["pc"], 0): r["size"] for r in data["functions"]}
        self.assertEqual(
            [sizes[x] for x in (0x30E7B0, 0x30B8B0, 0x30C140)], [2108, 240, 784]
        )
        self.assertTrue(
            all((match.HERE.parent / r["src"]).is_file() for r in data["functions"])
        )

    def test_menu_imports_resolve_to_ee_objects(self):
        base, full = match.linker_symbols(), match.linker_symbols(True)
        defs = {r["symbol"]: r["address"] for r in match.specs(True)[0]}
        for name, addr in (("finish", "0x2fd8b0"), ("resource_at", "0x2f3f30")):
            self.assertIn(f"{name} = {addr};", base.splitlines())
            self.assertEqual(defs[name], addr)
        self.assertFalse(
            {line.partition(" = ")[0] for line in full.splitlines()} & defs.keys()
        )

    def test_runtime_receipts(self):
        cases = csvrows("world-routes.csv")
        hits = csvrows("world-stages.csv")
        actual = runtime(cases, hits)
        self.assertEqual(sum(r["ticks"] for r in actual), 72616)
        self.assertEqual(sum(r["currentPose"] for r in actual), 36)
        self.assertEqual(sum(r["exitFades"] for r in actual), 1)
        self.assertEqual(sum(r["steppedMask"] + r["heldMask"] for r in actual), 626)
        self.assertEqual(sum(r["steppedMist"] + r["heldMist"] for r in actual), 642)
        self.assertEqual([r["case"] for r in actual if r["exit"] >= 0], ["jp-cross"])
        with self.assertRaises(ValueError):
            runtime(cases, [dict(hits[0], jp="10000"), *hits[1:]])
        with self.assertRaises(ValueError):
            runtime(cases, hits[:-1])
