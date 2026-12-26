import struct
import unittest
from pathlib import Path
import sys

import match
import queue_graph
from mwlink import local_key
from core_graph import (
    ACTOR_TABLE,
    CORE,
    CORE_SHA256,
    SCENE_TABLE,
    VIEW_CORNERS,
    VIEW_ROWS,
    actors,
    child_routes,
    direct_calls,
    extents,
    local_switch,
    scenes,
    vector_counts,
    view_layouts,
    window_proof,
)
from record import checked_rows
from world_graph import ASSERTION, BASE, COMMIT, FIRST, WORLD_TABLE, stages

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from progress import (
    PAGE_DATA,
    add_calls,
    command_runs,
    csvrows,
    node_runs,
    render,
    report,
    runtime,
)


class BattleTests(unittest.TestCase):
    def test_queue_delay_and_conflicting_predecessors(self):
        enqueue = 3 << 26 | queue_graph.QUEUE >> 2
        # addiu a0,s0,224 / beqz s0,call / li a1,10 / nop / jal / li a2,8
        code = [
            0x260400E0,
            0x12000002,
            0x2405000A,
            0,
            enqueue,
            0x24060008,
            0x03E00008,
            0,
        ]

        def decode(words):
            data = struct.pack(f"<{len(words)}I", *words)
            return list(queue_graph.arguments(data, BASE, len(data), [BASE + 16]))

        (row,) = decode(code)
        self.assertEqual((row["queue"], row["code"], row["bytes"]), ("world", 10, 8))
        self.assertEqual(row["size_pc"], hex(BASE + 20))
        code[0] = 0x26040018
        self.assertEqual(decode(code)[0]["queue"], "scene")
        code[3] = 0x24050008
        with self.assertRaisesRegex(ValueError, "ambiguous queue"):
            decode(code)
        code[3] = 0
        code[6] = 0x1600FFFD  # a loop cannot reuse caller-saved argument facts
        with self.assertRaisesRegex(ValueError, "ambiguous queue"):
            decode(code + [0x03E00008, 0])

    def test_command_sources_and_positions(self):
        data = report()
        sites = data["queues"]
        self.assertEqual(len({r["owner"] for r in sites}), 14)
        self.assertEqual(len({r["site"] for r in sites}), 179)
        self.assertEqual(sum(r["bytes"] == 8 for r in sites), 45)
        self.assertEqual(
            sum(int(r["site"], 0) + 4 == int(r["size_pc"], 0) for r in sites), 142
        )
        world = [r["code"] for r in sites if r["queue"] == "world"]
        scene = [r["code"] for r in sites if r["queue"] == "scene"]
        self.assertEqual((len(world), len(scene)), (88, 91))
        self.assertEqual(set(world), set(range(51)) - {4, 37, 50})
        self.assertEqual(set(scene), set(range(34)))
        self.assertEqual(
            [r["code"] for r in sites if r["owner"] == "0x30e190"],
            [23, 5, 6, 3, 34, 35, 39, 13, 14, 15, 20, 21, 24, 25, 22, 26, 27, 10],
        )
        self.assertEqual([r["x"] for r in data["positions"][:3]], [256, 48, -48])
        with self.assertRaisesRegex(ValueError, "short position code"):
            queue_graph.position_writes(b"")
        with self.assertRaisesRegex(ValueError, "short position data"):
            list(queue_graph.position_rows(b""))

    def test_local_objects_are_scoped_by_registered_table(self):
        tables = [
            dict(unit="cue_speaker", address="0x4b3d50", size="56"),
            dict(unit="settings", address="0x4c3600", size="124"),
        ]
        self.assertEqual(local_key("@299", 0x4B3D50, 56, tables), "cue_speaker::@299")
        self.assertEqual(local_key("@299", 0x4C3640, 60, tables), "settings::@299")
        for addr, size in [(0x4B3D50, 57), (0x4B3D4F, 56), (0x4C3600, 0)]:
            with self.subTest(addr=addr), self.assertRaises(ValueError):
                local_key("@299", addr, size, tables)
        with self.assertRaises(ValueError):
            local_key("@299", 0x4C3640, 60, tables * 2)

    def test_call_graph_references(self):
        points = report()["inventory"]
        calls = [(r["pc"], *c) for r in points for c in r["calls"]]
        self.assertEqual(len(calls), 1305)
        self.assertEqual(sum(c[-1] == "j" for c in calls), 36)
        self.assertEqual(len({c[:2] for c in calls}), 777)
        cues = [c for c in calls if c[1] == "0x2f1bf0"]
        self.assertEqual(len(cues), 39)
        self.assertEqual(sum(c[0] == "0x3057b0" for c in cues), 34)
        self.assertEqual(sum(c[0] == "0x306230" for c in cues), 5)

    def test_call_graph_rejects_invalid_addresses(self):
        owner = CORE[0]
        data = bytearray(owner + 16 - BASE)
        entries = [dict(address=hex(owner), size=16, direct=2, exit="tail")]
        struct.pack_into(
            "<4I",
            data,
            owner - BASE,
            0x0C000000 | (owner >> 2),
            0,
            0x08000000 | (owner >> 2),
            0,
        )
        calls = list(direct_calls(data, entries))
        self.assertEqual([c["op"] for c in calls], ["jal", "j"])
        for bad in [
            calls[::-1],
            calls * 2,
            [dict(calls[0], op="j")],
            [dict(calls[0], target=hex(owner + 4))],
            [dict(calls[0], site=hex(owner + 12))],
        ]:
            with self.assertRaises(ValueError):
                add_calls(entries, [dict(pc=hex(owner), size=16)], bad)
        data[owner - BASE] ^= 1
        with self.assertRaises(ValueError):
            list(direct_calls(data, entries))

    def test_local_switch_ranges(self):
        valid = BASE + 4, BASE + 4, BASE + 12
        data = struct.pack("<3I", *valid)
        self.assertEqual(local_switch(data, BASE, 12, BASE + 4, 12), valid)
        for label in (BASE, BASE + 5, BASE + 16):
            with self.assertRaises(ValueError):
                local_switch(struct.pack("<I", label), BASE, 4, BASE + 4, 12)
        for length in (0, 2, 16):
            with self.assertRaises(ValueError):
                local_switch(data, BASE, length, BASE + 4, 12)

    def test_core_bounds_reject_fallthrough_and_crossing(self):
        # A return with an occupied delay slot and a tail call followed by padding.
        bounds = (BASE, BASE + 32)
        data = struct.pack("<8I", 0, 0x03E00008, 0x24020001, 0, 0x08004000, 0, 0, 0)
        self.assertEqual(
            list(extents(data, bounds)),
            [(BASE, 12, "return"), (BASE + 16, 8, "tail")],
        )
        for offset, value in ((12, 1), (0, 0x10000003), (16, 0), (16, 0x08040004)):
            bad = bytearray(data)
            struct.pack_into("<I", bad, offset, value)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                list(extents(bad, bounds))

    def test_scene_shared_label(self):
        data = bytearray(SCENE_TABLE - BASE + 136)
        for op in range(34):
            n = 15 if op in (30, 31) else op - (2 if op >= 32 else 0)
            label = 0x3066B0 + 16 * n
            struct.pack_into("<I", data, SCENE_TABLE - BASE + 4 * op, label)
            struct.pack_into(
                "<4I",
                data,
                label - BASE,
                0x0C000000 | ((0x304000 + n * 16) >> 2),
                0,
                0x10000000 | ((0x3068C8 - label - 12) // 4),
                0,
            )
        self.assertEqual(len(set(scenes(data).values())), 32)
        for pc in (0x3066B4, 0x3066B8, SCENE_TABLE + 120):
            bad = data.copy()
            bad[pc - BASE] ^= 16
            with self.subTest(pc=pc), self.assertRaises(ValueError):
                scenes(bad)

    def test_actor_state_labels_and_dispatch(self):
        data = bytearray(ACTOR_TABLE + 32 - BASE)
        slots = [0, 3, 1, 2, 3, 4, 5, 6]
        for state, slot in enumerate(slots):
            label = 0x303160 + 16 * slot
            struct.pack_into("<I", data, ACTOR_TABLE - BASE + 4 * state, label)
            struct.pack_into(
                "<4I",
                data,
                label - BASE,
                0x0C000000 | ((0x302A70 + 16 * slot) >> 2),
                0,
                0x10000000 | ((0x3031E8 - label - 12) // 4),
                0,
            )
        self.assertEqual(len(set(actors(data).values())), 7)
        for pc in (0x303164, 0x303168, 0x30316C, ACTOR_TABLE + 4):
            bad = data.copy()
            bad[pc - BASE] ^= 16
            with self.subTest(pc=pc), self.assertRaises(ValueError):
                actors(bad)
        self.assertEqual(
            [r["entry"] for r in report()["actors"]],
            [
                "0x302a70",
                "0x303060",
                "0x302a80",
                "0x302b70",
                "0x303060",
                "0x303070",
                "0x303090",
                "0x302f70",
            ],
        )

    def test_battle_only_denominator(self):
        data = report()
        points = data["inventory"]
        self.assertEqual((len(points), sum(p["size"] for p in points)), (496, 153776))
        self.assertEqual(sum(bool(p["scene"]) for p in points), 32)
        self.assertEqual(sum(len(p["scene"]) for p in points), 34)
        views = data["views"]
        self.assertEqual(
            [(v["top"], v["bottom"]) for v in views],
            [(0, 223), (0, 223), (0, 111), (112, 223), (0, 223)],
        )
        self.assertTrue(all((v["left"], v["right"]) == (0, 639) for v in views))
        self.assertEqual([v["shift"] for v in views], [0, 8, -48, 64, 0])
        self.assertEqual([round(v["scale"], 3) for v in views], [1, 0.8, 0.8, 0.8, 1])
        self.assertEqual(
            [(v["x0"], v["x1"], v["y0"], v["y1"]) for v in views],
            [(-160, 160, -112, 112), (-200, 200, -100, 80)]
            + [(-200, 200, -85, 65)] * 3,
        )
        self.assertEqual(CORE[1] - CORE[0] - sum(p["size"] for p in points), 3040)
        self.assertEqual(
            {
                r["address"]
                for r in match.rows(match.BATTLE / "core.tsv")
                if not int(r["direct"])
            },
            {"0x2e95d0", "0x2e9670", "0x2e9c10"},
        )
        self.assertEqual(
            [r["battleCount"] for r in data["history"][:5]], [17, 17, 60, 112, 147]
        )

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

    def test_contiguous_core_and_dependencies(self):
        data = report()
        proof = data["build"]["window"]
        self.assertEqual(
            proof,
            dict(
                start=hex(CORE[0]),
                end=hex(CORE[1]),
                size=156816,
                body=153776,
                functions=496,
                gaps=366,
                padding=3040,
                sha256=CORE_SHA256,
            ),
        )
        core = [f for f in data["functions"] if f["core"]]
        self.assertEqual(len(core), 496)
        self.assertEqual(sum(f["size"] for f in core), proof["body"])
        self.assertEqual(
            {f["name"] for f in core if f["step"] == "RE1-S"},
            {"select_page", "build_children", "queue_standard_cues"},
        )
        native = [f for f in core if f["pc"] not in data["platform"]]
        self.assertEqual((len(native), sum(f["size"] for f in native)), (491, 125568))
        boundary = data["boundary"]
        self.assertEqual((boundary["mutations"], data["mutations"]), (920, 952))
        self.assertEqual(boundary["external"], 60)
        self.assertEqual(len(boundary["sites"]), 235)
        self.assertEqual(
            boundary["roots"],
            {
                "0x2e9df0": 19,
                "0x2e9ee0": 472,
                "0x2e9f40": 4,
                "0x2eccb0": 7,
                "0x2eced0": 1,
            },
        )
        self.assertEqual(len(set(r["entry"] for r in data["commands"])), 32)
        self.assertEqual(data["commands"][24]["entry"], "0x3057b0")

    def test_whole_window_rejects_missing_symbols_or_fill(self):
        layout = [
            r for r in match.specs(True)[0] if CORE[0] <= int(r["address"], 0) < CORE[1]
        ]
        entries = match.rows(match.BATTLE / "core.tsv")
        lo, hi = CORE
        self.assertEqual(match.span_bounds(layout), CORE)
        self.assertEqual(match.span_bounds(layout[:-1])[1], 0x30EFEC)
        data = bytearray(hi - BASE)

        def check(group, block):
            return window_proof(data, entries, group, {lo: block})

        block = data[lo - BASE :]
        self.assertEqual(check(layout, block)["padding"], 3040)
        with self.assertRaisesRegex(ValueError, "symbol coverage"):
            check(layout[:30] + layout[31:], block)
        with self.assertRaisesRegex(ValueError, "battle window"):
            check(layout, block[:-8])
        data[-1] = 1
        with self.assertRaisesRegex(ValueError, "battle window"):
            check(layout, block)
        with self.assertRaisesRegex(ValueError, "nonzero padding"):
            check(layout, data[lo - BASE :])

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
        self.assertEqual(history["RE1-E"], (313, 60008, 25512))
        self.assertEqual(history["RE1-F"], (357, 69096, 34600))
        self.assertEqual(history["RE1-G"], (424, 76500, 42004))
        self.assertEqual(history["RE1-H"], (466, 86900, 52404))
        self.assertEqual(history["RE1-I"], (509, 96740, 62244))
        self.assertEqual(history["RE1-J"], (564, 106548, 72052))
        self.assertEqual(history["RE1-K"], (568, 109764, 75268))
        self.assertEqual(history["RE1-L"], (595, 121184, 86688))
        self.assertEqual(history["RE1-M"], (601, 130844, 96348))
        self.assertEqual(history["RE1-N"], (608, 135460, 100964))
        self.assertEqual(history["RE1-O"], (623, 141052, 106556))
        self.assertEqual(history["RE1-P"], (657, 153400, 118904))
        self.assertEqual(history["RE1-Q"], (658, 158668, 124172))
        self.assertEqual(history["RE1-R"], (659, 183660, 149164))
        self.assertEqual(history["RE1-S"], (662, 188272, 153776))
        self.assertEqual(
            [r["slot"] for r in data["tiles"]["maps"] if r["overlap"]], [37, 38]
        )
        self.assertEqual(sum(r["whole"] for r in data["tiles"]["maps"]), 98183)
        self.assertEqual(sum(r["hit"] for r in data["tiles"]["live"]), 1021)
        self.assertEqual(sum(data["meters"]["ticks"]), 120)
        self.assertEqual([r[6] for r in data["meters"]["styles"]], [104, 56])
        demos = data["demos"]
        self.assertEqual(sum(r["native"] for r in demos["lists"].values()), 1050)
        self.assertEqual(demos["lists"]["ST21"]["four"], 1)
        self.assertEqual(demos["lists"]["ST9"]["zero"], 1)
        self.assertEqual([r[0] for r in demos["modes"]], [0, 1, 1, 0, 0])
        self.assertEqual(demos["live"]["viewer"]["result"], 1)
        live = demos["live"].values()
        self.assertEqual(sum(r["decoded"] for r in live), 133)
        self.assertEqual(sum(r["native"] for r in live), 132)
        self.assertEqual(sum(r["again"] for r in live), 128)
        self.assertEqual(
            sum(demos["live"]["OP" + str(i)]["records"] for i in range(3)), 20
        )
        plans = data["turnPlans"]
        self.assertEqual(len(plans), 9)
        self.assertEqual(sum(p["size"] for p in plans), 25344)
        self.assertEqual(sum(p["changed"] for p in plans), 2429)
        self.assertEqual(sum(p["actions"] for p in plans), 21)
        self.assertEqual(sum(p["targets"] for p in plans), 39)
        self.assertEqual(sum(p["retained"] == "1" for p in plans), 3)
        self.assertEqual(sum(bool(s["symbol"]) for s in data["stages"]), 50)
        for low, high, totals in (
            (0x301E10, 0x303240, (21, 5028)),
            (0x306C60, 0x307D10, (19, 4124)),
            (0x2E9FA0, 0x2EA930, (15, 2356)),
        ):
            group = [
                f
                for f in data["functions"]
                if f["step"] <= "RE1-I" and low <= int(f["pc"], 0) < high
            ]
            self.assertEqual((len(group), sum(f["size"] for f in group)), totals)
        lines = [
            f
            for f in data["functions"]
            if f["step"] <= "RE1-H" and 0x2EF760 <= int(f["pc"], 0) < 0x2F22F0
        ]
        self.assertEqual((len(lines), sum(f["size"] for f in lines)), (52, 10912))
        at_g = {f["pc"] for f in data["functions"] if f["step"] <= "RE1-G"}
        scenes = {
            r["pc"] for r in data["inventory"] if 0x303240 <= int(r["pc"], 0) < 0x306C60
        }
        self.assertEqual(len(scenes), 55)
        self.assertEqual(scenes - at_g, {"0x3057b0"})
        first = {f["name"]: f["step"] for f in data["functions"]}
        at_d = [
            s for s in data["stages"] if s["symbol"] and first[s["symbol"]] <= "RE1-D"
        ]
        self.assertEqual(len(at_d), 36)
        self.assertEqual(sum(sum(s["hits"]) for s in at_d), 66667)
        at_e = [
            s for s in data["stages"] if s["symbol"] and first[s["symbol"]] <= "RE1-E"
        ]
        self.assertEqual(len(at_e), 44)
        self.assertEqual(sum(sum(s["hits"]) for s in at_e), 72470)
        sizes = {int(r["pc"], 0): r["size"] for r in data["functions"]}
        self.assertEqual(
            [sizes[x] for x in (0x30E7B0, 0x30B8B0, 0x30C140)], [2108, 240, 784]
        )
        self.assertTrue(
            all((match.HERE.parent / r["src"]).is_file() for r in data["functions"])
        )

    def test_script_inventory_and_replay(self):
        tracks = report()["tracks"]
        archives = tracks["archives"]
        rows = [
            dict(zip(tracks["columns"], v))
            for group in archives.values()
            for v in group
        ]
        self.assertEqual(len(rows), 2017)
        self.assertEqual(
            [
                sum(r[k] for r in rows)
                for k in (
                    "blocks",
                    "sequences",
                    "referenced",
                    "nodes",
                    "views",
                    "keys",
                    "commands",
                )
            ],
            [2704, 24764, 24309, 1400637, 11903, 22113116, 286956],
        )
        weapons = rows[:1263]
        self.assertEqual(sum(bool(r["blocks"]) for r in weapons), 1243)
        self.assertEqual(sum(bool(r["type129"]) for r in weapons), 35)
        self.assertEqual(
            [i for i, r in enumerate(weapons) if r["type131"]],
            [133, 304, 336, 443, 469, 537, 589, 833, 1256],
        )
        self.assertEqual(
            [(i, r["overEight"]) for i, r in enumerate(rows) if r["overEight"]],
            [(0, 6)],
        )
        self.assertEqual(
            [
                sum(r[k] for r in tracks["viewer"])
                for k in ("parts", "nodes", "commands", "requests")
            ],
            [1285, 43348, 21, 118],
        )
        self.assertEqual(
            [
                sum(r[k] for r in tracks["theatre"])
                for k in (
                    "parts",
                    "nodes",
                    "commands",
                    "requests",
                    "matched",
                    "verified",
                )
            ],
            [464, 17162, 14, 59, 110, 14],
        )
        self.assertEqual(
            [(a["sourceX"], a["x"]) for a in tracks["theatre"][0]["examples"]],
            [(-40, 40), (48, -48)],
        )

    def test_child_paths_and_matrix_calls(self):
        paths = report()["childRoutes"]
        self.assertEqual(
            [r["entry"] for r in paths],
            ["0x300880", "0x300ca0", "0x301068", "0x3011e0", "0x301300", "0x301630"],
        )
        self.assertEqual(sum(bool(r["parent"]) for r in paths), 5)
        self.assertEqual(
            paths[2], dict(types="133", entry="0x301068", scene="", parent="")
        )
        with self.assertRaisesRegex(ValueError, "short child"):
            list(child_routes(b""))

    def test_platform_code_and_delay_slot(self):
        data = report()
        self.assertEqual(
            data["build"]["vu"],
            {
                "0x2f47b0": 7,
                "0x2f4c20": 60,
                "0x2f5810": 30,
                "0x2fd630": 10,
            },
        )
        selected = [
            f
            for f in data["functions"]
            if f["core"] and f["step"] <= "RE1-K" and f["pc"] in data["platform"]
        ]
        self.assertEqual((len(selected), sum(f["size"] for f in selected)), (4, 3216))
        self.assertEqual(data["platform"]["0x2f3360"], "EE")
        self.assertEqual(data["platform"]["0x2f5810"], "VU0")
        sample = struct.pack("<4I", 0x36 << 26, 0x12 << 26, 0x03E00008, 0x3E << 26)
        self.assertEqual(
            vector_counts(sample, [dict(address=hex(BASE), size=16)]), {hex(BASE): 3}
        )

    def test_sprite_branches_and_inputs(self):
        from test_sprites import WRITERS
        from progress import sprite_data

        data = report()
        branches = data["sprites"]["branches"]
        for b in branches:
            ids = WRITERS[bool(b["texture"]), b["axis"]]
            case = {0: 2, 1: 0, 2: 1, 3: 3}[b["kind"]]
            self.assertEqual(int(b["pc"], 0), ids[case])
            order = "0213" if b["axis"] == "x" else "0123"
            self.assertEqual(b["order"], [order, order[:3], order[1:], "03"][b["kind"]])
        args = [
            csvrows("sprite-" + suffix + ".csv")
            for suffix in ("writers", "routes", "rounding")
        ]
        for i, fld in enumerate(("calls", "paths", "nearest2")):
            damaged = args.copy()
            damaged[i] = [
                dict(args[i][0], **{fld: "0" if i != 1 else "2f0000=1"}),
                *args[i][1:],
            ]
            with self.assertRaises(ValueError):
                sprite_data(data["build"], *damaged)

    def test_view_layout_parser_rejects_invalid_geometry(self):
        data = bytearray(VIEW_CORNERS + 192 - BASE)
        for i in range(5):
            struct.pack_into(
                "<ff4iH2xf",
                data,
                VIEW_ROWS - BASE + i * 32,
                0,
                1,
                0,
                639,
                0,
                223,
                184,
                490,
            )
        for i in range(3):
            for corner in range(4):
                struct.pack_into(
                    "<4f",
                    data,
                    VIEW_CORNERS - BASE + i * 64 + corner * 16,
                    (corner & 1) + i,
                    corner >> 1,
                    0,
                    1,
                )
        self.assertEqual([v["x0"] for v in view_layouts(data)], [0, 1, 2, 2, 2])
        for addr, value in (
            (VIEW_ROWS + 4, float("nan")),
            (VIEW_ROWS + 8, 1),
            (VIEW_CORNERS + 16, 7),
            (VIEW_CORNERS + 12, 0),
        ):
            bad = data.copy()
            struct.pack_into("<f", bad, addr - BASE, value)
            with self.assertRaises(ValueError):
                list(view_layouts(bad))
        with self.assertRaises(ValueError):
            list(view_layouts(data[:-1]))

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

    def test_object_controls_separate_from_world_coverage(self):
        cases = csvrows("world-routes.csv")
        controls = csvrows("nodes.csv")
        runs = node_runs(cases, controls)
        self.assertEqual(sum(r["staged"] + r["ready"] for r in runs), 80)
        self.assertEqual(sum(r["actorShadows"] for r in runs), 42)
        self.assertEqual(sum(r["otherShadows"] for r in runs), 32)
        self.assertEqual(sum(r["upload"] for r in runs), 22678)
        for key in ("seed", "joined", "input", "circle", "locked", "returned"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                node_runs(cases, [dict(controls[0], **{key: "1"}), *controls[1:]])

    def test_scene_trace_is_not_a_frame_count(self):
        page = report()
        inputs = csvrows("world-routes.csv"), page["stages"], page["inventory"]
        runs, graph = csvrows("cutins.csv"), csvrows("scene-commands.csv")
        commands, cutins = command_runs(*inputs, runs, graph)
        self.assertEqual(sum(r["ticks"] for r in cutins), 145232)
        self.assertEqual(
            {r["op"] for r in commands if not sum(r["hits"])}, {9, 10, 14, 28, 29}
        )
        self.assertEqual({r["case"] for r in cutins if r["skipped7"]}, {"650", "721"})
        self.assertEqual(
            [
                sum(r[k] for r in cutins)
                for k in (
                    "standardBuilds",
                    "splitBuilds",
                    "queued7",
                    "bound7",
                    "bound8",
                    "fixed",
                )
            ],
            [24, 10, 9, 7, 10, 10],
        )
        for key in (
            "checked",
            "joined",
            "splitVisits",
            "standardBuilds",
            "bound7",
            "loads18",
            "returned",
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                command_runs(*inputs, [dict(runs[0], **{key: "0"}), *runs[1:]], graph)
        for key in ("entry", "op", "jp", "label"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                command_runs(*inputs, runs, [dict(graph[0], **{key: "77"}), *graph[1:]])
