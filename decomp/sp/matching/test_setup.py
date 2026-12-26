"""Check the shared map-to-animation unit and its two EE layouts."""

import json
import shutil
import struct
import subprocess
import unittest
from unittest.mock import patch

import match
import setup_build as sb
import setup_record as record
import setup_replay


class SetupTests(unittest.TestCase):
    def test_full_links(self):
        data = record.report()
        self.assertEqual(data["shared"], dict(relocated=9, changed=7, identical=2))
        self.assertEqual(len(data["items"]), 18)
        self.assertEqual(sum(r["words"] for r in data["items"]), 144)
        self.assertEqual(sum(c["scope"] == "external" for c in data["calls"]), 25)
        self.assertEqual(len(data["calls"]), 64)
        for key, version in data["versions"].items():
            sp = key == "sp"
            w = version["window"]
            m = version["mw"]
            sub = w["setup"]
            self.assertEqual(
                (m["functions"], w["functions"]), (522, 517) if sp else (504, 499)
            )
            self.assertEqual(
                (version["body"], version["text"], version["data"], version["tables"]),
                (163892, 167056, 2916, 23) if sp else (161652, 164664, 2964, 23),
            )
            self.assertEqual(
                (m["checked_bytes"], version["mutations"]),
                (169972, 927) if sp else (167628, 896),
            )
            self.assertEqual(
                (m["r26"], m["internal_r26"]), (1608, 1376) if sp else (1581, 1344)
            )
            self.assertEqual(
                (sub["calls"], sub["internal"], sub["padding"]), (64, 36, 116)
            )
            self.assertEqual(sub["body"], 7788 if sp else 7708)
            self.assertEqual(
                sub["map_sites"], [hex(sb.CALLERS[key] + i) for i in (0, 8)]
            )
            self.assertEqual(m["menu_sites"], 0)
            self.assertEqual(w["end"], hex(sb.LIMITS[key]))
            layout, _ = sb.settings(key)
            group = next(
                g for g in match.spans(layout) if g[-1]["symbol"] == "prepare_animation"
            )
            self.assertEqual(
                match.span_bounds(group), (sb.window(key)[0], sb.LIMITS[key])
            )
            self.assertEqual(len([r for r in layout if r["unit"] == sb.UNIT]), 18)

    def test_bad_receipts(self):
        item = json.loads((sb.V / "build.json").read_text())["editions"]["sp"]
        calls = match.rows(sb.V / "calls.tsv")
        with (
            patch.dict(calls[-1], sp=calls[-2]["sp"]),
            self.assertRaisesRegex(ValueError, "invalid setup call"),
        ):
            record.validate("sp", item, calls)
        with (
            patch.dict(item["window"]["setup"], padding=112),
            self.assertRaisesRegex(ValueError, "incomplete setup"),
        ):
            record.validate("sp", item, calls)
        with (
            patch.dict(item, source_sha256="f" * 64),
            self.assertRaisesRegex(ValueError, "stale battle setup"),
        ):
            record.validate("sp", item, calls)

    def test_crew_boundary(self):
        full = record.report()["crew"]
        self.assertEqual(
            (full["rows"], full["changed"], full["nominal"]), (94, 73, 162)
        )
        for k in sb.ED:
            self.assertEqual(
                [r["scan"] for r in full["full"][k]], [6, 6] if k == "sp" else [17, 9]
            )
        with self.assertRaisesRegex(ValueError, "length"):
            record.crew_scan(b"", "original")
        with self.assertRaisesRegex(ValueError, "invalid pilot group"):
            record.crew_scan(struct.pack("<760h", *([1] * 760)), "sp")

    @unittest.skipUnless(shutil.which("clang"), "requires clang")
    def test_layout(self):
        for version in ([], ["-DSRWZ_MAINLINE=1"]):
            for target in ("mipsel-none-elf", "wasm32-unknown-unknown"):
                subprocess.run(
                    [
                        "clang",
                        "--target=" + target,
                        "-fforce-enable-int128",
                        "-std=c11",
                        "-I.",
                        "-Ibattle",
                        "-Ianimation",
                        "-I" + str(sb.V),
                        "-fsyntax-only",
                        "-Wall",
                        "-Wextra",
                        "-Werror",
                        "-Wno-sign-compare",
                        "-Wno-unused-parameter",
                        *version,
                        "tests/setup_layout.c",
                        str(sb.V / "map_setup.c"),
                    ],
                    check=True,
                    cwd=match.HERE,
                )

    @unittest.skipUnless(
        all(shutil.which(p) for p in ("clang", "wasm-ld", "node")),
        "requires wasm tools",
    )
    def test_all_crew_subsets(self):
        setup_replay.execute(setup_replay.crew_cases())
