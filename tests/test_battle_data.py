"""The battle package restores its members and refuses others; only what was baked from the disc gets in."""
from contextlib import redirect_stdout
import csv
import importlib.util
from io import BytesIO, StringIO
import json
import lzma
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/widescreen")]
import battle_data as data  # noqa: E402
from srwz import codec  # noqa: E402
from widescreen import check_battle  # noqa: E402
from widescreen.battle import common_slot  # noqa: E402


class CommonLayout(unittest.TestCase):
    def test_v053_cutin_slot_and_both_neighbours(self):
        def slot(start, size=2048):
            return SimpleNamespace(extent_lba=start, size=size)

        for size in (25106656, 25106640):
            self.assertEqual((size + 2047) // 2048, data.TCI_SECTORS)
        end = 30000
        first = end - data.TCI_SECTORS
        base = SimpleNamespace(m={"BTL/TRICMN.BIN": slot(1), "BTL/SRVC.BIN": slot(end - 3),
                                  "BTL/TCI.BIN": slot(end - 2, 4096), "BTL/TBG.BIN": slot(end)},
                               read=lambda _: b"moved without changes")
        current = SimpleNamespace(m={**base.m, "BTL/SRVC.BIN": slot(first - 1),
                                     "BTL/TCI.BIN": slot(first, 25106656)}, read=base.read)
        check_battle.cutin_layout(base, current)
        for key, bad in (("BTL/SRVC.BIN", slot(first)), ("BTL/TCI.BIN", slot(first - 1)),
                         ("BTL/TCI.BIN", slot(first, 2048 * data.TCI_SECTORS + 16)),
                         ("BTL/TBG.BIN", slot(end + 1))):
            with patch.dict(current.m, {key: bad}), self.assertRaises(ValueError):
                check_battle.cutin_layout(base, current)
        current.read = lambda _: b"changed"
        with self.assertRaisesRegex(ValueError, "SRVC"):
            check_battle.cutin_layout(base, current)

    def test_fit_cutins_retries_without_touching_an_unedited_member(self):
        class Pool:
            def map(self, work, tasks, chunk):
                return [work(task) for task in tasks]

        slots = [bytes(128), bytes(128), bytes(256)]
        def squeeze(source, contents, *, max_output_size=None):
            self.assertIs(source, slots[contents[0]])
            if max_output_size is not None and max_output_size < 96:
                raise codec.CodecWorkerError("does not fit")
            return bytes(max_output_size or 128)

        with patch.object(data.codec, "splice_stream", side_effect=squeeze):
            new = {0: b"\0", 1: b"\1"}
            self.assertIs(data.fit_cutins(slots, new, slots, Pool(), {}, 512), slots)
            out = data.fit_cutins(slots, new, slots, Pool(), {}, 448)
            self.assertEqual(list(map(len, out)), [96, 96, 256])
            self.assertIs(out[2], slots[2])
            with self.assertRaisesRegex(ValueError, "TCI is 16 bytes too large"):
                data.fit_cutins(slots, new, slots, Pool(), {}, 432)
            self.assertEqual(list(map(len, slots)), [128, 128, 256])

    def test_readback_uses_the_sectors_the_game_selects(self):
        entry = SimpleNamespace(extent_lba=12, size=2 * 2048)
        row = SimpleNamespace(row=lambda key: (5, 13, 1) if key == 7 else None)
        common = "BTL/TRICMN.BIN"
        for key in (common, "BTL/TWP.BIN"):
            disc = SimpleNamespace(m={key: entry})
            table = {key: (7, 12, 2)}
            if key == common:
                self.assertEqual(check_battle.location(disc, table, [row, row], key),
                                 [(12, 2), (13, 1), (13, 1)])
            else:
                with self.assertRaisesRegex(ValueError, "unexpected language copy"):
                    check_battle.location(disc, table, [row], key)
            with self.assertRaisesRegex(ValueError, "catalogue"):
                check_battle.location(disc, {key: (7, 11, 2)}, [], key)

    def test_shorter_cameras_keep_both_language_addresses(self):
        for previous in (714240, 714208):
            short = previous - 5024 - 1968
            first = b"A" * short
            second = b"B" * short
            packed = common_slot(first) + common_slot(second)
            boundary = 349 * 2048
            self.assertEqual(len(packed), 2 * boundary)
            self.assertEqual(packed[:short], first)
            self.assertEqual(packed[boundary:boundary + short], second)
            self.assertFalse(any(packed[short:boundary] + packed[boundary + short:]))

    def test_larger_copy_rounds_up_without_truncation(self):
        full = bytes(349 * 2048)
        self.assertEqual(common_slot(full), full)
        self.assertEqual(common_slot(full + b"x"), full + b"x" + bytes(2047))


@unittest.skipUnless(codec._rust_compressor_path().is_file(), "build the Rust codec first")
class PackageTests(unittest.TestCase):
    def setUp(self):
        rows = [b"%05d track of a battle script; " % (i * 7919 % 100_003) for i in range(900)]
        pictures = bytes(i * i >> 3 & 255 for i in range(4096))
        self.old = [b"".join(rows) + pictures, bytes(64)]     # the second stays
        self.new = [b"".join(rows[:300] + [b"one that is new "] + rows[300:]) + pictures, bytes(64)]
        self.pictures = len(pictures)
        ends = [0, len(self.new[0]), len(self.new[0]) + 64]
        literals = bytearray()
        members = [data.difference("TRICMN", old, new, data.ranges((old, new)), literals) for old, new in zip(self.old, self.new)]
        self.table = struct.pack("<3I", 0, len(self.old[0]), len(self.old[0]) + 64)
        index = {"TRICMN": {"segments": data.sha(self.table), "table": ends, "members": members}}
        head = json.dumps({"sources": data.sources(), "archives": index}).encode()
        with tempfile.NamedTemporaryFile() as f:
            f.write(data.MAGIC + lzma.compress(len(head).to_bytes(4, "little") + head + literals))
            f.flush()
            self.package = data.Package(f.name)
        self.literals = len(literals)

    def test_patch(self):
        new, table, spans = self.package.patch("TRICMN", b"".join(self.old), self.table)
        self.assertEqual(new, b"".join(self.new))
        self.assertEqual(struct.unpack("<3I", table)[1], len(self.new[0]))
        self.assertTrue(spans)
        self.assertLess(self.literals, 100)

    def test_other_pictures_are_kept(self):
        at = len(self.old[0]) - 100
        old = self.old[0][:at] + bytes(100)
        new, *_ = self.package.patch("TRICMN", old + self.old[1], self.table)
        self.assertEqual(new, self.new[0][:-100] + bytes(100) + self.new[1])

    def test_readback_names_stale_member_and_checks_translation_tail(self):
        patch, table, _ = self.package.patch("TRICMN", b"".join(self.old), self.table)

        def check(result, segments=table):
            return check_battle.readback(BytesIO(b"".join(self.old)), BytesIO(result),
                                         "TRICMN", self.package, self.table, segments)

        self.assertEqual(check(patch), 2)
        with self.assertRaisesRegex(ValueError, "TRICMN:0"):
            check(b"".join(self.old))
        with self.assertRaisesRegex(ValueError, "TRICMN:0"):
            check(patch[:-65] + b"!" + patch[-64:])  # one wrong pixel in the copied tail
        with self.assertRaisesRegex(ValueError, "TRICMN:1"):
            check(patch[:-1])
        with self.assertRaisesRegex(ValueError, "TRICMN.SEG"):
            check(patch, self.table)

    def test_another_script_is_refused(self):
        with self.assertRaises(ValueError):
            self.package.patch("TRICMN", b"X" + self.old[0][1:] + self.old[1], self.table)
        with self.assertRaises(ValueError):
            self.package.patch("TRICMN", b"".join(self.old), bytes(12))
        with self.assertRaisesRegex(ValueError, "TRICMN:1 is not the one"):         # nor one that stays
            self.package.patch("TRICMN", self.old[0] + b"X" * 64, self.table)

    def test_check_names_what_to_bake_again(self):
        def disc(old, table=self.table, second=self.old[1]):
            files = {"BTL/TRICMN.BIN": old + second, "BTL/TRICMN.SEG": table}
            return SimpleNamespace(read=files.__getitem__)
        other = b"X" + self.old[0][1:]
        self.package.check(disc(self.old[0]))
        self.package.check(disc(other), tables=True)
        with self.assertRaisesRegex(ValueError, r"TRICMN:0: run .*make_packs\.py"):
            self.package.check(disc(other))
        with self.assertRaisesRegex(ValueError, "TRICMN:1: run"):
            self.package.check(disc(self.old[0], second=b"X" * 64))
        with self.assertRaisesRegex(ValueError, "TRICMN:0: run"):
            self.package.check(disc(self.old[0]), [other + self.old[1]])
        with self.assertRaisesRegex(ValueError, "another edition"):
            self.package.check(disc(self.old[0], bytes(12)), tables=True)

    def test_check_names_what_the_package_is_older_than(self):
        disc = SimpleNamespace(read={"BTL/TRICMN.SEG": self.table}.__getitem__)
        rules, drawing = "docs/battle-wide-re1/wide_cases.py", data.DRAWINGS + "/strips/none.png"
        self.package.sources[drawing] = "0"                                         # one this checkout has not
        self.package.check(disc, tables=True)
        self.package.sources[rules] = "0"
        with self.assertRaisesRegex(ValueError, rf"older than {rules}: run .*make_packs\.py"):
            self.package.check(disc, tables=True)
        del self.package.sources[rules]
        with self.assertRaisesRegex(ValueError, rules):
            self.package.check(disc, tables=True)

    def test_chain_extensions_are_bake_inputs(self):
        table = "docs/battle-wide-re1/wide-tails.json"
        self.assertEqual(self.package.sources[table], data.sha((ROOT / table).read_bytes()))
        del self.package.sources[table]
        with self.assertRaisesRegex(ValueError, "wide-tails.json"):
            self.package.check(None, tables=True)

    def test_rotated_joins_are_bake_inputs(self):
        table = "docs/battle-wide-re1/wide-ray-joins.csv"
        self.assertEqual(self.package.sources[table], data.sha((ROOT / table).read_bytes()))
        del self.package.sources[table]
        with self.assertRaisesRegex(ValueError, "wide-ray-joins.csv"):
            self.package.check(None, tables=True)

    def test_a_package_of_the_old_format_is_refused(self):
        with tempfile.NamedTemporaryFile() as f:
            f.write(b"SRWZBW01")
            f.flush()
            with self.assertRaisesRegex(ValueError, r"make_packs\.py"):
                data.Package(f.name)


@unittest.skipUnless(codec._rust_compressor_path().is_file(), "build the Rust codec first")
class PackTests(unittest.TestCase):
    """pack() of a disc with one archive of two members, the first of them changed by the bake."""
    rows = 2  # of them in the table

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(data, "LEVEL", ()))
        self.enterContext(patch.object(data, "MOVED", ("TRICMN",)))
        self.old, self.new = [b"a" * 64, b"b" * 64], [b"a" * 64 + b"c" * 16, b"b" * 64]
        files = {"BTL/TRICMN.BIN": b"".join(self.old), "BTL/TRICMN.SEG": struct.pack("<3I", 0, 64, 128)}
        self.disc = SimpleNamespace(read=files.__getitem__)
        (self.folder / "own").mkdir()
        (self.folder / "own/TRICMN0000.dat").write_bytes(self.new[0])

    def pack(self, **changes):
        rows = [{"archive": "TRICMN", "member": n, "changed": int(a != b), "sha256": data.sha(b), "note": "",
                 "old_sha256": data.sha(a)} for n, (a, b) in enumerate(zip(self.old, self.new))]
        rows[0] |= changes
        with (self.folder / "own.csv").open("w") as f:
            writer = csv.DictWriter(f, rows[0])
            writer.writeheader()
            writer.writerows(rows[:self.rows])
        with redirect_stdout(StringIO()):
            data.pack(self.disc, self.folder / "out.pack", [self.folder / "own"], {"made": "by"})
        return data.Package(self.folder / "out.pack")

    def test_pack(self):
        package = self.pack()
        self.assertEqual(package.sources, {"made": "by"})
        self.assertEqual(package.patch("TRICMN", b"".join(self.old), self.disc.read("BTL/TRICMN.SEG"))[0], b"".join(self.new))

    def test_what_was_not_baked_from_the_disc_is_refused(self):
        self.rows = 1                                                               # one that would stay
        with self.assertRaisesRegex(ValueError, "not baked from this disc: TRICMN:1$"):
            self.pack()
        self.rows = 2
        for changes, message in (
                ({"old_sha256": data.sha(b"another disc's")}, "not baked from this disc: TRICMN:0$"),
                ({"sha256": data.sha(b"another bake's")}, "not what its table lists: .*TRICMN0000.dat"),
                ({"note": "too large"}, "TRICMN:0 cannot be packed: too large"),
                ({"note": "too many nodes"}, "TRICMN:0 cannot be packed: too many nodes"),
                ({"archive": "TICI"}, "TICI:0 cannot be packed: its archive stays")):
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                self.pack(**changes)
        with self.assertRaises(FileNotFoundError):
            data.baked([self.folder / "forgotten"])
        self.assertFalse((self.folder / "out.pack").exists())


@unittest.skipUnless(importlib.util.find_spec("numpy") and importlib.util.find_spec("PIL") and shutil.which("clang"),
                     "the baker needs NumPy, Pillow and clang")
class PackParallelism(unittest.TestCase):
    def test_budget_shared_by_edition_groups(self):
        path = ROOT / "docs/battle-wide-re1/make_packs.py"
        spec = importlib.util.spec_from_file_location("make_battle_packs", path)
        builder = importlib.util.module_from_spec(spec)
        with patch.object(sys, "path", sys.path.copy()):
            spec.loader.exec_module(builder)
        for limit in range(1, 9):
            jobs = builder.pack_jobs(limit)
            self.assertEqual([group for group, _ in jobs], [("sp",), ("original", "best")])
            self.assertEqual(sum(size for _, size in jobs[:min(2, limit)]), limit)
            for group, size in jobs:
                self.assertTrue(1 <= size <= 4)
                with redirect_stdout(StringIO()), patch.object(builder, "Disc"), patch.object(builder, "pack") as compress:
                    builder.write(group, dict.fromkeys(group), ROOT, dict.fromkeys(group), {}, size)
                self.assertEqual([c.kwargs["workers"] for c in compress.call_args_list], [size] * len(group))

    def test_inner_pool_obeys_budget(self):
        for limit, explicit, expected in [(1, None, 1), (5, 2, 2), (8, None, 4)]:
            with self.subTest(limit=limit, explicit=explicit), patch.dict(data.os.environ, SRWZ_WORKERS=str(limit)):
                with patch.object(data, "baked", return_value={}), patch.object(data.multiprocessing, "get_context") as ctx:
                    ctx.return_value.Pool.side_effect = InterruptedError
                    with self.assertRaises(InterruptedError):
                        data.pack(None, None, [], {}, workers=explicit)
                    ctx.return_value.Pool.assert_called_once_with(expected)


class OnceTests(unittest.TestCase):
    def test_the_second_pack_does_only_what_the_first_has_not(self):
        class Pool:
            asked = []

            def map(self, work, tasks, chunk):
                self.asked += (tasks := list(tasks))
                return map(work, tasks)

        def joined(task):
            return task[0] + bytes([task[1]])

        known, first, second = {}, [(b"a", 1), (b"b", 1)], [(b"a", 1), (b"a", 2), (b"a", 2)]
        self.assertEqual(data.once(Pool(), joined, first, known), [b"a\1", b"b\1"])
        self.assertEqual(data.once(Pool(), joined, second, known), [b"a\1", b"a\2", b"a\2"])
        self.assertEqual(Pool.asked, [*first, (b"a", 2)])


class SourcesTests(unittest.TestCase):
    def test_every_file_the_baker_uses_is_bound(self):
        modules = subprocess.run([sys.executable, "-c", "import sys, bake_wide_backgrounds, bake_wide_library\n"
                                  "print(*(getattr(m, '__file__', None) or '' for m in list(sys.modules.values())), sep='\\n')"],
                                 cwd=ROOT / "docs/battle-wide-re1", capture_output=True, text=True, check=True).stdout.split("\n")
        matching = ROOT / "decomp/sp/matching"
        parts = [name for unit in ("wide_bake", "wide_keys") for name in subprocess.run(
            ["clang", "-MM", "-I.", "-Ibattle", f"tests/{unit}.c"], cwd=matching, capture_output=True, text=True,
            check=True).stdout.replace("\\\n", " ").split()[1:]]
        used = {path.resolve() for path in [*map(Path, filter(None, modules)), *(matching / name for name in parts)]}
        used = {str(path.relative_to(ROOT)) for path in used if path.is_relative_to(ROOT)}
        used = {name for name in used if not name.startswith(("tools/", ".venv/"))}
        # test_turns.py only says where it lies
        self.assertEqual(used - {"decomp/sp/matching/test_turns.py"},
                         {name for name in data.sources() if name.endswith((".py", ".c", ".h"))})


if __name__ == "__main__":
    unittest.main()
