"""Check the published RE1-B evidence without a game disc, runner or toolchain."""

import csv
from pathlib import Path
from unittest import TestCase

HERE = Path(__file__).resolve().parent
MATCH = HERE.parents[1] / "decomp/sp/matching"


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f, delimiter="\t" if path.suffix == ".tsv" else ","))


class ViewerEvidence(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.routes = read(HERE / "menu.csv")
        cls.calls = read(HERE / "menu-calls.csv")
        cls.hits = read(HERE / "menu-hits.csv")
        cls.layout = read(MATCH / "layout.tsv")

    def test_route_counts(self):
        self.assertEqual(len({r["case"] for r in self.routes}), 85)
        for disc, cases, played, refused, ticks, calls in (
            ("jp", 74, 10, 2, 37727, 272),
            ("v4", 11, 8, 1, 2462, 204),
        ):
            group = [r for r in self.routes if r["disc"] == disc]
            self.assertEqual(len(group), cases)
            self.assertEqual(sum(bool(r["returned"]) for r in group), played)
            self.assertEqual(sum(r["error"] == "-1" for r in group), refused)
            self.assertEqual(sum(int(r["validateCalls"]) for r in group), calls)
            self.assertTrue(all(r["ticks"] == r["transitions"] for r in group))
            self.assertEqual(sum(int(r["ticks"]) for r in group), ticks)
            for sym, n in (
                ("viewer_tick", ticks),
                ("viewer_transition", ticks),
                ("validate", played + refused),
            ):
                self.assertEqual(
                    [int(r[disc]) for r in self.hits if r["symbol"] == sym], [n]
                )
        jp = [r for r in self.routes if r["disc"] == "jp"]
        self.assertEqual(len({r["seedSHA256"] for r in jp}), 1)
        self.assertEqual(
            {int(s) for r in jp for s in r["handlers"].split()}, set(range(15))
        )

    def test_confirm_and_return(self):
        for r in self.routes:
            self.assertEqual(int(r["scene"]), 72 if r["case"] == "exit" else 73)
            if not r["trigger"]:
                self.assertFalse(r["checked"] or r["end"])
                continue
            trigger = int(r["triggerFrame"])
            self.assertEqual(int(r["checked"]) - trigger, 2)
            if r["error"] == "-1":
                self.assertFalse(
                    any(r[k] for k in ("launch", "init", "end", "returned"))
                )
                self.assertEqual(
                    r["diagnosis"], "00020404" if r["disc"] == "jp" else "00020101"
                )
                continue
            self.assertEqual(r["error"], "0")
            self.assertEqual(
                (int(r["launch"]) - trigger, int(r["init"]) - trigger), (32, 75)
            )
            self.assertLess(int(r["init"]), int(r["end"]))
            self.assertLess(int(r["end"]), int(r["returned"]))

    def test_clear_position(self):
        cleared = [r for r in self.routes if r["clearSidePos"]]
        self.assertEqual(len(cleared), 14)
        self.assertEqual(sum(bool(r["returned"]) for r in cleared), 7)
        self.assertEqual(
            {r["clearSidePos"] for r in cleared}, {"1/1", "1/2", "0/1", "1/3", "0/4"}
        )
        self.assertEqual(
            [int(r["jp"]) for r in self.calls if r["callee"] == "clear_position"],
            [6, 4, 2, 2],
        )
        for row in cleared:
            self.assertEqual(row["disc"], "jp")
            before, after = row["leaderSlot"].split("->")
            if row["leaderFlags"] == "4":
                self.assertEqual((before, after), ("0", "4"))
                if row["returned"]:
                    self.assertEqual(row["slot"], after)
            else:
                self.assertEqual(before, after)

    def test_unique_targets_and_call_sites(self):
        by_address = {r["address"]: r["symbol"] for r in self.layout}
        self.assertEqual(len({r["site"] for r in self.calls}), 277)
        for r in self.calls + self.hits:
            if "site" in r:
                self.assertEqual(by_address[r["target"]], r["callee"])
            else:
                self.assertEqual(by_address[r["address"]], r["symbol"])
        direct = {r["target"] for r in self.calls}
        actual = {r["target"] for r in self.calls if int(r["jp"])}
        reached = {r["address"] for r in self.hits if int(r["jp"])}
        self.assertEqual((len(direct), len(actual), len(reached)), (110, 109, 161))
        self.assertFalse(direct - reached)
        self.assertEqual(direct - actual, {"0x423c20"})
        self.assertEqual(
            {r["site"] for r in self.calls if not int(r["jp"])},
            {"0x42ebe8", "0x42ec10", "0x42f3b0", "0x430558"},
        )

    def test_separate_entry_and_battle_control(self):
        modes = read(HERE / "modes.csv")
        self.assertEqual(
            [(r["mode"], r["argument"], r["hint4"], r["hint7"]) for r in modes],
            [("normal", "1", "0", "0"), ("simple", "0", "67", "67")],
        )
        self.assertTrue(
            all(
                (r["stack"], r["inputInit"], r["ticks"]) == ("0 2", "0", "68")
                for r in modes
            )
        )
        battle = {
            r["symbol"]
            for r in read(HERE / "entries.csv")
            if int(r["scene"]) in (57, 58) and r["symbol"] != "battle_end"
        }
        self.assertEqual(len(battle), 17)
        menu = {r["symbol"] for r in self.hits if int(r["jp"])}
        reached = menu | battle | {"viewer_enter", "init_input"}
        self.assertEqual(len(reached), 180)
        self.assertEqual(
            {r["symbol"] for r in self.layout} - reached,
            {"push_hint", "viewer_idle", "update_viewer_scene"},
        )

    def test_no_hidden_variant_masks(self):
        rows = read(HERE / "variant.csv")
        self.assertEqual({r["disc"] for r in rows}, {"v4"})
        self.assertEqual(
            {r["address"] for r in rows},
            {"0x411478", "0x41855c", "0x4185a4", "0x4185b0", "0x42fe18"},
        )
        for r in rows:
            self.assertNotEqual(r["jp_le"], r["variant_le"])
            self.assertEqual(len(bytes.fromhex(r["jp_le"])), 4)
            self.assertEqual(len(bytes.fromhex(r["variant_le"])), 4)
