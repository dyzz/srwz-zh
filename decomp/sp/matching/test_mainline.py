"""Byte and graph invariants for the original and The Best animation objects."""

from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import animation_build as ab
import mainline_build as z
import mainline_record as mr
import match
import queue_graph


class MainlineTests(unittest.TestCase):
    def test_battle_only(self):
        data = mr.report()
        self.assertEqual(
            data["shared"], {"relocated": 195, "changed": 160, "identical": 131}
        )
        self.assertEqual(data["changes"], {"r26": 1399, "lo16": 950, "r32": 145})
        self.assertEqual(data["queues"], {"world": 88, "scene": 91, "callers": 14})
        self.assertEqual(len(data["spOnly"]), 18)
        self.assertIn("phase_play", data["spOnly"])
        self.assertEqual(
            {f["name"] for f in data["items"]} | set(data["spOnly"]),
            {r["symbol"] for r in ab.specs()[0]},
        )
        self.assertEqual(data["objects"], 215)
        self.assertEqual(
            sum(p.parent == z.Z for p in z.source_files() if p.suffix == ".c"), 15
        )
        for key, v in data["versions"].items():
            self.assertEqual(v["window"]["functions"], 481)
            self.assertEqual(len(v["window"]["inbound"]), 7)
            self.assertEqual(len({r["target"] for r in v["window"]["inbound"]}), 5)
            self.assertEqual(v["mw"]["functions"], 486)
            self.assertEqual((v["body"], v["text"], v["data"]), (153944, 156840, 1364))
            self.assertEqual((v["mw"]["checked_bytes"], v["mutations"]), (158204, 861))
            self.assertEqual(
                (v["mw"]["r26"], v["mw"]["internal_r26"], v["external"]),
                (1517, 1305, 57),
            )
            self.assertEqual(v["member"], z.EDITIONS[key].member)
        for f in data["items"]:
            self.assertTrue((match.HERE.parent / f["src"]).is_file())

    @unittest.skipUnless(shutil.which("clang"), "clang is required for EE layout tests")
    def test_mips_sources_and_layout(self):
        sources = [str(p) for p in z.source_files() if p.suffix == ".c"]
        subprocess.run(
            [
                "clang",
                "--target=mipsel-none-elf",
                "-fforce-enable-int128",
                "-std=c11",
                "-I.",
                "-Ibattle",
                "-Ianimation",
                "-I../../z/matching",
                "-DSRWZ_MAINLINE=1",
                "-fsyntax-only",
                "tests/battle_layout.c",
                *sources,
            ],
            cwd=match.HERE,
            check=True,
        )

    def test_offsets_are_not_masked(self):
        rel = {0: (4, "play", 0x0C000000, 0)}
        left = mr.Region(struct.pack("<II", 0x0C100000, 1), rel)
        right = mr.Region(struct.pack("<II", 0x0C100100, 1), rel)
        self.assertEqual(list(mr.changes(left, right)), [(0, "r26", "play")])
        self.assertEqual(mr.vs_sp(left, right), ("relocated", "-"))
        self.assertEqual(mr.vs_sp(left, left), ("identical", "-"))
        for fixup in [
            (4, "other", 0x0C000000, 0),
            (4, "play", 0x0C000001, 0),
            (4, "play", 0x0C000000, 4),
        ]:
            modified = mr.Region(left.data, {0: fixup})
            self.assertEqual(mr.vs_sp(left, modified), ("changed", "0x0"))
            with self.assertRaisesRegex(ValueError, "relocations differ"):
                list(mr.changes(left, modified))
        changed = mr.Region(struct.pack("<II", 0x0C100000, 15), rel)
        self.assertEqual(mr.vs_sp(left, changed), ("changed", "0x4"))
        with self.assertRaisesRegex(ValueError, "unexplained word"):
            list(mr.changes(left, changed))
        self.assertEqual(
            mr.vs_sp(left, mr.Region(left.data[:4], rel)), ("changed", "0x4")
        )

    def test_meter_change_is_exactly_one_unloaded_byte(self):
        a, b = b"code\0@499\0", b"code\0@491\0"
        section = (".strtab", 3, 0, 0, 4, 6)

        def symbols(data):
            return [(data[5:9].decode(), 0, 32, 1, 8)]

        with (
            patch.object(match, "elf_sections", return_value=[section]) as sections,
            patch.object(mr.mwlink, "symbols", side_effect=symbols),
        ):
            self.assertEqual(mr.check_meter_label(a, b, 0), 8)
            for bad in (a, b[:3] + b"x" + b[4:], b + b" ", b"code\0@401\0"):
                with self.assertRaises(ValueError):
                    mr.check_meter_label(a, bad, 0)
            with self.assertRaises(ValueError):
                mr.check_meter_label(a, b, 4)
            sections.return_value = [(".strtab", 3, 2, 0, 4, 6)]
            with self.assertRaises(ValueError):
                mr.check_meter_label(a, b, 0)

    def test_queue_edition_guard(self):
        src = """/* 00100000 */
        #ifdef SRWZ_MAINLINE
        queue_op(&b->script, 18, 8);
        #else
        queue_op(p, 12, 0);
        #endif
        /* 00100010 */
        queue_op(p, 0, 0);"""

        def requests(body, z=False):
            return list(queue_graph.source_requests(body, "/* 00100000 */", mainline=z))

        self.assertEqual(requests(src), [("scene", 12, 0)])
        self.assertEqual(requests(src, True), [("world", 18, 8)])
        for bad in [
            src.replace("#ifdef", "#if"),
            src.replace("#endif", ""),
            src.replace(", 12", ", code"),
        ]:
            with self.assertRaises(ValueError):
                requests(bad)
        rows = match.rows(z.Z / "queues.tsv")
        calls = match.rows(z.Z / "calls.tsv")
        layout = match.rows(z.Z / "layout.tsv")
        for k, v in [
            ("pointer", "0x3"),
            ("code", "30"),
            ("displacement", "224"),
            ("site", "0x0"),
        ]:
            with self.assertRaises(ValueError):
                mr.check_queues([dict(rows[0], **{k: v}), *rows[1:]], calls, layout)

    def test_census_rejects_unknown_and_unreachable_targets(self):
        base = z.cg.BASE
        spec = z.Edition("test", "", 128, base + 128, (base + 32, base + 64))
        data = bytearray(128)

        def write(offset, word):
            struct.pack_into("<I", data, offset, word)

        def call(offset, target):
            write(offset, 3 << 26 | (base + target) >> 2)

        call(0, 32)
        call(32, 48)
        write(112, 0x03E00008)
        layout = [dict(address=hex(base + n), size="16") for n in (32, 48)]
        self.assertEqual(
            z.census(spec, data, layout), [dict(site=hex(base), target=hex(base + 32))]
        )
        call(32, 36)
        with self.assertRaisesRegex(ValueError, "entry set"):
            z.census(spec, data, layout)
        call(32, 48)
        write(48, 0x0320F809)
        with self.assertRaisesRegex(ValueError, "indirect"):
            z.census(spec, data, layout)
        call(48, 48)
        write(32, 0)
        with self.assertRaisesRegex(ValueError, "unreachable"):
            z.census(spec, data, layout)

    def test_stale_ledgers(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in [
                "build.json",
                "baseline.tsv",
                "changes.tsv",
                "calls.tsv",
                "queues.tsv",
            ]:
                shutil.copyfile(z.Z / name, folder / name)
            for name in ["baseline.tsv", "changes.tsv", "calls.tsv", "queues.tsv"]:
                p = folder / name
                raw = p.read_bytes()
                p.write_bytes(raw + b"\n")
                with self.assertRaisesRegex(ValueError, "changed ledger"):
                    mr.report(folder)
                p.write_bytes(raw)
