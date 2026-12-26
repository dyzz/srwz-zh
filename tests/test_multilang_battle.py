"""A release puts the 16:9 battles in last and stops early without their data."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/widescreen")]
import build_multilang as build  # noqa: E402
from battle import wide_receipt  # noqa: E402

EDITIONS = ["original", "best", "sp"]


class BattleStageTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.stages, self.fail = [], None
        early = self.folder / "early"
        for name, value in {
            "EARLY_FRONTENDS": early, "GO": early / "go", "LOGS": self.folder / "logs",
            "battle_package": self.package, "run": self.run_stage,
            "build": lambda *a, **k: self.stages.append(("build", a[0])),
            "build_sp_early": lambda *a: True, "check_authored": lambda *a, **k: None,
            "assemble": lambda edition, out, force: self.stages.append((f"assemble-{edition}", None)),
        }.items():
            self.enterContext(patch.object(build, name, value))
        self.enterContext(patch("freeze_title_version.refresh_current_badge", return_value="v-test"))
        for edition in EDITIONS:
            self.package(edition).touch()

    def package(self, edition):
        return self.folder / f"{edition}.pack"

    def run_stage(self, name, command):
        self.stages.append((name, command))
        if name == self.fail:
            raise SystemExit(f"{name} failed")
        if name.startswith(("widescreen-", "battle-")) and "--replace" in command:
            output = Path(command[4])
            output.write_text(name)
            output.with_suffix(".receipt.json").write_text("{}")

    def discs(self, version):
        build.build_discs(SimpleNamespace(force_rebuild=False, out_dir=self.folder, release_version=version),
                          EDITIONS, ["zh-hant-tw", "zh-hant-hk"])
        return [name for name, _ in self.stages]

    def test_release_discs_end_with_the_battles(self):
        names = self.discs("1.2.3")
        self.assertEqual(names[:4], ["battle-code", *(f"battle-check-{e}" for e in EDITIONS)])
        self.assertLess(names.index("battle-check-sp"), names.index("corpus-coverage"))
        self.assertEqual({*names[-3:]}, {f"music-player-{e}" for e in EDITIONS})
        self.assertEqual(names.count("build"), 6)               # three languages, then SP's three readbacks
        for edition in EDITIONS:
            steps = [names.index(f"{stage}-{edition}") for stage in ("widescreen", "battle", "music-player")]
            self.assertEqual(steps, sorted(steps))
        commands = dict(self.stages)
        for edition in EDITIONS:
            final = self.folder / f"multilang-{edition}-wide.iso"
            wide, battle = commands[f"widescreen-{edition}"], commands[f"battle-{edition}"]
            self.assertEqual(wide[3], str(self.folder / f"multilang-{edition}.iso"))
            self.assertEqual(battle[3], wide[4])
            self.assertNotEqual(battle[3], str(final))
            self.assertEqual(battle[4:6], [str(final), str(self.package(edition))])
            self.assertEqual(commands[f"music-player-{edition}"][3:5],
                             [str(final), str(self.folder / f"multilang-{edition}-release.iso")])
            self.assertEqual(commands[f"battle-check-{edition}"][3], str(self.folder / f"multilang-{edition}.iso"))
        # the step between leaves its receipt only
        self.assertEqual(list(self.folder.glob("*.iso")), [])
        self.assertEqual(len(list(self.folder.glob("multilang-*-wide.receipt.json"))), 3)

    def test_the_disc_is_checked_before_the_battles_go_in(self):
        names = self.discs("1.2.3")
        for edition in EDITIONS:
            checks = [i for i, name in enumerate(names) if name == f"battle-check-{edition}"]
            self.assertEqual(len(checks), 2)
            self.assertLess(checks[1], names.index(f"widescreen-{edition}"))
        self.assertLess(names.index("assemble-best"), names.index("widescreen-best"))

    def test_no_disc_gets_the_release_name_while_a_check_fails(self):
        def readback(edition, *_a, **_k):
            if edition == "sp":
                raise SystemExit("sp readback failed")
        with patch.object(build, "build", readback), self.assertRaisesRegex(SystemExit, "readback"):
            self.discs("1.2.3")
        self.assertFalse([name for name, _ in self.stages if name.startswith("music-player")])

    def test_a_missing_package_stops_the_build_at_once(self):
        self.package("best").unlink()
        with self.assertRaisesRegex(SystemExit, r"best\.pack with tools/widescreen/battle_data\.py pack"):
            self.discs("1.2.3")
        self.assertEqual(self.stages, [])

    def test_without_the_battles_a_disc_does_not_get_the_final_name(self):
        self.fail = "battle-original"
        with self.assertRaises(SystemExit):
            self.discs("1.2.3")
        self.assertFalse((self.folder / "multilang-original-wide.iso").exists())

    def test_other_builds_need_no_package(self):
        self.package("sp").unlink()
        names = self.discs(None)
        self.assertFalse([name for name in names if name.startswith(("battle", "widescreen"))])


class ReceiptTests(unittest.TestCase):
    def test_goes_on_from_the_display_stage(self):
        with tempfile.TemporaryDirectory() as folder:
            disc = Path(folder) / "disc.partial.iso"
            disc.write_bytes(b"disc")
            identity = wide_receipt("sp", disc)["output"]
            self.assertEqual(wide_receipt("sp", disc)["input"], identity)
            before = {"edition": "sp", "input": {"size": 1}, "output": identity, "wide_enabled": {"default": 0}}
            path = Path(folder) / "disc.partial.receipt.json"
            path.write_text(json.dumps(before))
            self.assertEqual(wide_receipt("sp", disc), before)
            with self.assertRaisesRegex(ValueError, "another disc"):
                wide_receipt("best", disc)
            disc.write_bytes(b"other")
            with self.assertRaisesRegex(ValueError, "another disc"):
                wide_receipt("sp", disc)


if __name__ == "__main__":
    unittest.main()
