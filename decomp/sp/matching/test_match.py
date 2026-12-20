import struct
import unittest

from audit import survey
from match import HERE, checked, compare, joined_ranges, report, rows, spans
from menu_graph import BASE, TABLE, inspect_menu


class MatchingTests(unittest.TestCase):
    def test_link_target_and_delay_slot(self):
        # Synthetic JAL and a delay slot. Neither word may be masked.
        code = bytes.fromhex("0100000c 00000000")
        self.assertEqual(compare(0x1000, code, 0x1000, code), ("MATCH", "-"))
        for i in range(len(code)):
            changed = bytearray(code)
            changed[i] ^= 1
            status, difference = compare(0x1000, code, 0x1000, changed)
            self.assertEqual(status, "DIFF")
            self.assertEqual(difference.split()[0], hex(0x1000 + i))

    def test_extent(self):
        code = bytes(8)
        for other in (bytes(4), bytes(12)):
            self.assertEqual(compare(0, code, 0, other)[0], "SIZE")
        self.assertEqual(compare(0, code, 4, code)[0], "ADDRESS")

    def test_wrong_revision(self):
        with self.assertRaises(ValueError):
            checked(b"wrong", "0" * 64, "test")

    def test_only_bridge_natural_alignment(self):
        rows = [
            {"address": "0x1000", "size": "12"},
            {"address": "0x1010", "size": "16"},
            {"address": "0x1020", "size": "8"},
            {"address": "0x1040", "size": "8"},
        ]
        self.assertEqual(spans(rows), [rows[:3], rows[3:]])

    def test_layout_and_historical_ranges(self):
        layout = rows(HERE / "layout.tsv")
        data = rows(HERE / "tables.tsv")
        code = rows(HERE / "baseline.tsv")
        tables = rows(HERE / "data-baseline.tsv")
        self.assertEqual(
            (len(layout), len(spans(layout)), sum(int(r["size"]) for r in layout)),
            (183, 50, 35796),
        )
        self.assertEqual((len(data), sum(int(r["size"]) for r in data)), (9, 425))
        self.assertEqual(len({r["symbol"] for r in layout + data}), 192)
        for specs, results in ((layout, code), (data, tables)):
            self.assertEqual(specs, [{k: r[k] for k in specs[0]} for r in results])
            for row in results:
                self.assertEqual(
                    (row["size"], row["original_sha256"], "MATCH"),
                    (row["compiled"], row["compiled_sha256"], row["status"]),
                )
        old = rows(HERE / "controls/re1a.tsv")
        self.assertEqual(len(old), 30)
        for r in old:
            self.assertIn(r, code)

    def test_tables_may_end_on_a_byte_boundary(self):
        row = dict(symbol="test", section="data", address=hex(BASE), size="7")
        built = {"test": (BASE, b"123456X")}
        result = report([row], built, b"1234567")
        self.assertEqual(result[0]["first_difference"], "0x100006 37->58")
        self.assertEqual(built, {})
        row.pop("section")
        with self.assertRaises(ValueError):
            report([row], {"test": (BASE, b"1234567")}, b"1234567")

    def test_duplicate_handlers_and_wrong_frame(self):
        image = bytearray(TABLE - BASE + 68)
        layout = rows(HERE / "layout.tsv")
        with self.assertRaisesRegex(ValueError, "handler table"):
            inspect_menu(image, layout)
        struct.pack_into(
            "<16I", image, TABLE - BASE, *(int(r["address"], 0) for r in layout[:16])
        )
        with self.assertRaisesRegex(ValueError, "input pointer"):
            inspect_menu(image, layout)

    def test_joined_holes_and_padding(self):
        # A tiny synthetic ELF. Two four-byte functions share a span with
        # twelve bytes of padding. No assembler, linker or game data needed.
        layout = [dict(address=hex(BASE + n), size="4") for n in (0, 16)]
        names = b"\0.text.100000\0.shstrtab\0"
        code = b"ABCD" + bytes(12) + b"WXYZ"
        hdr = bytearray(52)
        hdr[:6] = b"\x7fELF\1\1"
        struct.pack_into("<I", hdr, 32, len(hdr))
        struct.pack_into("<HHH", hdr, 46, 40, 3, 2)
        start = len(hdr) + 40 * 3
        sec = struct.pack("<10I", 1, 1, 6, BASE, start, len(code), 0, 0, 4, 0)
        strings = struct.pack(
            "<10I", 14, 3, 0, 0, start + len(code), len(names), 0, 0, 1, 0
        )
        elf = hdr + bytes(40) + sec + strings + code + names
        self.assertEqual(joined_ranges(elf, code, layout, []), {BASE: code})
        bad = bytearray(elf)
        bad[start + 12] ^= 1
        with self.assertRaisesRegex(ValueError, "DIFF 0x10000c"):
            joined_ranges(bad, code, layout, [])
        for field, value, message in [
            (8, 0, "missing"),
            (12, BASE + 4, "ADDRESS"),
            (20, 16, "SIZE"),
        ]:
            bad = bytearray(elf)
            struct.pack_into("<I", bad, 92 + field, value)
            with self.assertRaisesRegex(ValueError, message):
                joined_ranges(bad, code, layout, [])
        with self.assertRaisesRegex(ValueError, "truncated"):
            joined_ranges(elf[:-1], code, layout, [])

    def test_switch_survey_classifies_both_opcodes(self):
        # Adjust index, range check, build table address, load and branch.
        ops = (
            [
                0,
                0x2C410002,
                0x10200008,
                0x3C030010,
                0x00021080,
                0x24630040,
                0x00431021,
                0x8C420000,
                0x00400008,
            ]
            + [0] * 7
            + [BASE, BASE + 4]
        )
        for opcode, name in [(8, "addi"), (9, "addiu")]:
            ops[0] = (opcode << 26) | (4 << 21) | (2 << 16) | 0xFFF4
            (result,) = survey(struct.pack("<18I", *ops))
            self.assertEqual((result["opcode"], result["immediate"]), (name, -12))
        ops[-1] = BASE + 1
        self.assertFalse(list(survey(struct.pack("<18I", *ops))))

    def test_mw_relocations(self):
        from mwlink import relocated

        gp = 0x4D2870
        self.assertEqual(relocated(2, 0x54, 0x4309D0, gp), 0x430A24)
        self.assertEqual(relocated(4, 0x0C000000, 0x432DC0, gp), 0x0C10CB70)
        self.assertEqual(relocated(5, 0x3C010000, 0x4CACEC, gp), 0x3C01004D)
        self.assertEqual(relocated(6, 0x24210008, 0x4CACEC, gp), 0x2421ACF4)
        self.assertEqual(relocated(7, 0x93820000, 0x4CB494, gp), 0x93828C24)
        for kind, word, target in (
            (7, 0x93820000, 0x4A09B0),
            (4, 0, 0x432DC0),
            (4, 0x0C000000, 0x432DC1),
            (5, 0, 0x4CACEC),
            (123, 0, 0),
        ):
            with self.assertRaises(ValueError):
                relocated(kind, word, target, gp)

    def test_low_addend_crosses_high_half(self):
        from mwlink import pair_halves, relocated

        hi = (0x2ED158, 5, "active_battle", 0x3C050000)
        lo = (0x2ED160, 6, "active_battle", 0x24A534C8)
        self.assertEqual(list(pair_halves([hi, lo])), [(*hi, 0x34C8), (*lo, 0)])
        self.assertEqual(relocated(5, hi[3], 0x685870, 0, 0x34C8), 0x3C050069)
        self.assertEqual(relocated(6, lo[3], 0x685870, 0), 0x24A58D38)
        self.assertEqual(relocated(5, hi[3], 0x688000, 0, 0xFFFF), 0x3C050068)
        self.assertEqual(relocated(5, hi[3] + 1, 0x688000, 0, 0x8000), 0x3C050069)
        for records in ([lo], [hi], [hi, hi], [hi, (lo[0], 6, "other", lo[3])]):
            with self.assertRaises(ValueError):
                list(pair_halves(records))

    def test_native_layout(self):
        from mwlink import script

        spec = rows(HERE / "layout.tsv")
        tables = rows(HERE / "tables.tsv")
        lcf = script(spec, tables)
        self.assertEqual(lcf.count("  . = "), len(spans(spec)) + len(tables))
        self.assertEqual(lcf.count(".o(.text)"), 102)
        self.assertNotIn("PROVIDE", lcf)
        self.assertNotIn("clear_position =", lcf)
        self.assertNotIn("viewer_tick =", lcf)
        self.assertIn("  . = 0x411790;", lcf)
        self.assertNotIn("  . = 0x411860;", lcf)
        self.assertIn("  dispatch.o(.data)", lcf)
        pairs = rows(HERE / "mwlink.tsv")
        self.assertEqual(len(pairs), 5)
        self.assertEqual(len({r["elf_sha256"] for r in pairs}), 1)
        for pair in pairs:
            self.assertEqual(
                sum(int(pair[k]) for k in "r32 r26 hi16 lo16 gprel16".split()), 2432
            )
            self.assertEqual(
                (pair["functions"], pair["checked_bytes"], pair["result"]),
                ("183", "37085", "MATCH"),
            )

    def test_compiler_controls(self):
        from matrix import profiles
        from mwlink import B50, B52

        checks = rows(HERE / "matrix.tsv")
        self.assertEqual(len(checks), len(list(profiles())))
        self.assertEqual(len({r["compiler"] for r in checks}), 14)
        passed = [r for r in checks if r["joined"] == "MATCH"]
        self.assertEqual(
            (len(passed), sum(r["zero_based"] == "True" for r in passed)), (14, 2)
        )
        self.assertEqual(
            {r["compiler"] for r in passed if r["zero_based"] == "False"}, {B50, B52}
        )
        self.assertEqual(
            {(r["opt"], r["functions"], r["tables"], r["propagation"]) for r in passed},
            {("4,p", "183", "9", "local")},
        )
        # Including failures, every pair of trials must have the same per-item results.
        pair = [
            [
                {k: v for k, v in r.items() if k != "compiler"}
                for r in checks
                if r["compiler"] == build
            ]
            for build in (B50, B52)
        ]
        self.assertEqual(len(pair[0]), 28)
        self.assertEqual(pair[0], pair[1])

    def test_static_receipts(self):
        from audit import MUTATIONS

        negatives = rows(HERE / "negative.tsv")
        self.assertEqual(
            {int(r["address"], 0) for r in negatives if r["result"] == "detected"},
            set(MUTATIONS),
        )
        sample = rows(HERE / "switches.tsv")
        self.assertEqual(len(sample), 33)
        self.assertEqual({r["opcode"] for r in sample}, {"addiu"})
        refs = rows(HERE / "references.tsv")
        pushes = [r for r in refs if r["symbol"] == "menu_push"]
        self.assertEqual(len(pushes), 38)
        self.assertTrue(all(r["owner"] != "-" and r["kind"] == "jal" for r in pushes))
        self.assertEqual(
            [(r["site"], r["kind"]) for r in refs if r["symbol"] == "viewer_idle"],
            [("0x4a09ac", "address")],
        )
