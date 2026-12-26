"""Exercise the independent link scope and its projection on the progress page."""

import unittest
from unittest.mock import patch
import struct

import animation_build as ab
import animation_record
from core_graph import CORE
import match


class AnimationTests(unittest.TestCase):
    def test_animation_only_inputs(self):
        layout, tables = ab.specs()
        units = {r["unit"] for r in layout + tables}
        sources = [p for p in match.sources(ab.ROOTS, units) if p.suffix != ".h"]
        self.assertEqual({s.stem for s in sources}, units)
        self.assertEqual({s.suffix for s in sources}, {".c"})
        self.assertNotIn("viewer_tick", {r["symbol"] for r in layout})
        self.assertEqual((len(layout), len(tables), len(units)), (504, 21, 221))
        self.assertEqual(
            [match.span_bounds(g) for g in match.spans(layout)],
            [
                (0x174320, 0x174488),
                (0x174C10, 0x174C8C),
                (0x181FD0, 0x182304),
                (0x18F930, 0x18F998),
                ab.WINDOW,
            ],
        )
        self.assertEqual(sum(int(r["size"]) for r in layout), 156104)

    def test_undefined_references_only(self):
        layout, tables = ab.specs()
        imports = ab.imports_for(
            [
                "materialize_pool",
                "get_tile",
                "mark_text_dirty",
                "world_cases",
                "load_index",
            ],
            layout,
            tables,
        )
        self.assertEqual(imports, "_gp = 0x4d2870;\nmark_text_dirty = 0x13b730;\n")
        with self.assertRaisesRegex(ValueError, "missing"):
            ab.imports_for(["unknown"], layout, tables)
        with patch.object(
            match,
            "linker_symbols",
            return_value="_gp = 0x4d2870;\ninside = 0x2e8ceb;\n",
        ):
            with self.assertRaisesRegex(ValueError, "alias inside"):
                ab.imports_for(["inside"], layout, tables)

    def test_not_every_external_is_dedicated(self):
        data = bytearray(0x200)
        for pc, target in ((8, 0x154), (0x40, 0x100), (0x80, 0x154), (0x90, 0x110)):
            struct.pack_into("<I", data, pc, (3 << 26) | (target >> 2))
        with patch.multiple(ab.cg, BASE=0, MAIN_END=len(data), CORE=(0x40, 0xA0)):
            self.assertEqual(ab.dedicated(data), {0x100: [0x40], 0x110: [0x90]})

    def test_relocation_cannot_substitute_a_script_symbol(self):
        text = struct.pack("<2I", 3 << 26 | 1, 0)
        layout = [
            dict(address="0x100000", size="4", symbol="caller"),
            dict(address="0x4", size="0", symbol="callee"),
        ]
        rel = struct.pack("<II", 0x100000, 4)

        def check(symbol, registered=True):
            with (
                patch.object(ab.mwlink, "symbols", return_value=[symbol]),
                patch.object(ab.mwlink, "section", return_value=rel),
            ):
                return ab.verify_calls(
                    b"",
                    text,
                    layout if registered else layout[:1],
                    [],
                    "callee = 0x4;\n",
                )

        self.assertEqual(check(("callee", 4, 8, 2, 4))[0]["scope"], "local")
        self.assertEqual(check(("callee", 4, 0, 0, 4), False)[0]["scope"], "external")
        for invalid in [
            ("callee", 4, 0, 0, 4),
            ("callee", 4, 8, 2, 0xFFF1),
            ("alias", 4, 8, 2, 4),
            ("callee", 8, 8, 2, 4),
        ]:
            with self.assertRaises(ValueError):
                check(invalid)
        with self.assertRaises(ValueError):
            check(("alias", 4, 0, 0, 4), False)

    def test_all_helpers_are_exposed_by_the_core(self):
        data = animation_record.report()
        self.assertEqual(
            (data["body"], data["text"], data["tablebytes"]), (156104, 159152, 1316)
        )
        self.assertEqual(
            data["info"]["mutations"], {"code": 504, "padding": 367, "data": 21}
        )
        self.assertEqual(data["info"]["mw"]["internal_r26"], 1337)
        self.assertEqual(data["external"], 58)
        self.assertEqual(sum(f["adjacent"] for f in data["helpers"]), 3)
        self.assertEqual(sum(len(f["callers"]) for f in data["helpers"]), 32)
        for f in data["helpers"]:
            self.assertTrue(f["callers"])
            self.assertTrue(
                all(CORE[0] <= int(c["pc"], 0) < CORE[1] for c in f["callers"])
            )
            self.assertTrue((match.HERE.parent / f["src"]).is_file())
