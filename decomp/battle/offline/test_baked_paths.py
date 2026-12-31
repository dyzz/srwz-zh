"""Synthetic command groups and probe traces. No ROM or state files."""
from gzip import compress
from pathlib import Path
from struct import pack_into, unpack_from
from tempfile import TemporaryDirectory
from unittest import TestCase

from baked_paths import Choice, coverage, events, fewest, gaps, paths, scene_paths, spans, tri_seeds, tri_view
from script_assets import Resource
from baked_review import DemoMenu, artifacts, probe_environment, change, cut_requests, demo_formation, demo_source, intact, target_team, textures


class MenuDraws(TestCase):
    def test_substitution_uses_team_pilot_and_only_changes_unit_and_slot(self):
        single, team = bytearray(4296), bytearray(4296)
        for data in (single, team):
            pack_into("<I", data, 3608, 3)
        single[271], team[271] = 33, 44
        pack_into("<H", single, 280, 338)
        pack_into("<H", team, 280, 343)
        single[3348], team[3348] = 6, 3
        team[3349] = 47
        changed = demo_formation(single, bytes(team))
        self.assertEqual(changed[271], 44)
        self.assertEqual(unpack_from("<H", changed, 280)[0], 338)
        self.assertEqual(changed[3348:3350], bytes([6, 47]))
        self.assertEqual(team[3348], 3)
        for index in (3344, 3600, 3608, 3620):
            bad = bytearray(team)
            bad[index] = 1
            with self.assertRaises(ValueError):
                demo_formation(single, bad)
        with self.assertRaises(ValueError):
            demo_formation(single, team[:-1])

    def test_synthetic_formation_uses_team_entry(self):
        plan = {"2": dict(donor="", formation="", mode="simple"),
                "3": dict(donor="2", formation="7", mode="synthetic"),
                "7": dict(donor="", formation="", mode="normal")}
        self.assertIs(demo_source(plan, 3), plan["7"])
        self.assertIs(demo_source(plan, 2), plan["2"])
        plan["3"]["formation"] = ""
        self.assertIs(demo_source(plan, 3), plan["2"])
        plan["3"]["formation"] = "2"
        with self.assertRaisesRegex(ValueError, "formation"):
            demo_source(plan, 3)

    def test_tri_covers_first_draw_on_both_stage_discs(self):
        # The multiplier is verified when importing each stage snapshot.
        def stage_index(seed):
            return (((seed * 0x5851F42D4C957F2D + 1) >> 32) & 0x7fffffff) % 3

        self.assertEqual(set(map(stage_index, range(6))), {0, 2})
        seeds = list(tri_seeds(None, None))
        self.assertEqual(set(map(stage_index, seeds[:3])), {0, 1, 2})
        self.assertEqual(len(set(seeds)), len(seeds))

    def test_tri_retries_original_bootstrap_after_pilot_draws(self):
        from struct import pack
        self.assertEqual(list(tri_seeds(None, None)), [0, 1, 10, 2, 3, 4, 5])
        with TemporaryDirectory() as tmp:
            boot = Path(tmp) / "memory"
            state = (11 << 56) + 23
            with boot.open("wb") as f:
                f.seek(0x472E80)
                f.write(pack("<I", 512))
                f.seek(512 + 168)
                f.write(pack("<Q", state))
            self.assertEqual(list(tri_seeds(boot, {"state": 7})), [0, 1, state, 10, 2, 3, 4, 5])
            self.assertEqual(list(tri_seeds(boot, {"state": state})), [0, 1, 10, 2, 3, 4, 5])
            with boot.open("r+b") as f:
                f.seek(512 + 168)
                f.write(pack("<Q", 10))
            self.assertEqual(list(tri_seeds(boot, {"state": 7})).count(10), 1)

    def fixture(self):
        # A tiny synthetic choice table. The state iteration uses a simple
        # increment here, independent of the multiplier on any one disc.
        m = DemoMenu.__new__(DemoMenu)
        m.rom = bytearray(16384)
        m.multiplier = 1
        m.before = 1 << 32
        m.steps = 4
        pack_into("<b3xI", m.rom, m.PILOTS, 1, 0)
        pack_into("<b3xI", m.rom, m.PILOTS + 8, 2, m.BASE + 40)
        pack_into("<II", m.rom, 40, 24, 0)
        return m

    def test_pilot_and_idle_draws(self):
        m = self.fixture()
        self.assertEqual(m.predict(0), (1, m.before + 5))
        self.assertEqual(m.predict(1), (2, m.before + 6))
        pack_into("<I", m.rom, 44, 88)
        self.assertEqual(m.predict(1), (3, m.before + 7))
        m.before = 120 << 32
        self.assertEqual(m.predict(1), (3, m.before + 11))

    def test_pilot_table_bounds(self):
        m = self.fixture()
        with self.assertRaises(ValueError):
            m.predict(-1)
        pack_into("<I", m.rom, m.PILOTS + 12, m.BASE + m.PILOTS - 4)
        with self.assertRaises(ValueError):
            m.predict(1)

    def test_scenario_and_state(self):
        m = self.fixture()
        # No pilot table and an empty entry both keep the first draw.
        self.assertEqual(m.select(0), (1, m.before + 5, 2))
        self.assertEqual(m.select(1), (2, m.before + 6, 2))
        # An equality filter selects a single scenario, even though
        # the same sequence of draws would otherwise have selected 2.
        m.code = bytearray(16)
        m.filters = {}
        pack_into("<I", m.rom, 44, m.FIRST)
        pack_into("<4I", m.code, 0, 0x84820000, 0x38420009, 0x03E00008, 0x2C420001)
        self.assertEqual(m.select(1), (3, m.before + 7, 9))
        self.assertEqual(m.scenarios(m.FIRST), (9,))

    def test_filter_limits_and_delay_slots(self):
        m = self.fixture()
        m.code = bytearray(32)
        m.filters = {}
        # A short less-than filter returns the result of the delay slot.
        pack_into("<3I", m.code, 0, 0x84820000, 0x03E00008, 0x28420004)
        pack_into("<4I", m.code, 16, 0x84820000, 0x28420069, 0x03E00008, 0x38420001)
        self.assertEqual(m.scenarios(m.FIRST), (1, 2, 3))
        self.assertEqual(m.scenarios(m.FIRST + 16), (105, 106))
        with self.assertRaises(ValueError):
            m.scenarios(m.FIRST + 20)
        with self.assertRaises(ValueError):
            m.scenarios(m.END)
        # A two-sided interval, including the lower limit.
        ops = [0x84840000, 0x28830006, 0x14600005, 0x0000102D, 0x2881000B,
               0x10200002, 0, 0x64020001, 0x03E00008, 0]
        self.assertEqual([i for i in range(1, 107) if m.accepts(ops, i)], list(range(6, 11)))
        for code in ([0x84840000, 0x03E00008], [0x84840000, 0xA0800000],
                     [0x84840000, 0x1000FFFF, 0], [0x84840000, 0x03E00008, 0x64020003]):
            with self.assertRaises(ValueError):
                m.accepts(code, 3)


class Opponents(TestCase):
    def fixture(self, length, side):
        base = {4296: 80, 4256: 64}[length]
        turn = base + 3264
        team = base + 1628 * (side ^ 1)
        a, b = bytearray(length), bytearray(length)
        for ctx, count in ((a, 1), (b, 3)):
            pack_into("<I", ctx, turn + 276, side)
            pack_into("<I", ctx, turn + 268, count)
            pack_into("<I", ctx, team + 1620, count)
        a[turn + 287] = 1
        for i in range(3):
            pack_into("<h", b, team + 200 * (i + 1), i + 10)
            pack_into("<I", b, team + 200 * i + 188, 1200 + i)
            b[turn + 64 + 32 * i] = i
        return a, b, turn, team

    def test_replay_all_three(self):
        for length in (4296, 4256):
            for side in (0, 1):
                a, b, turn, team = self.fixture(length, side)
                b[turn] = 3
                source = turn - 3264 + 1628 * side
                pack_into("<II", a, source + 1608, 1, 131)
                pack_into("<II", b, source + 1608, 0, 129)
                pack_into("<I", b, team + 1612, 130)
                pack_into("<I", a, source + 1620, 1)
                pack_into("<I", b, source + 1620, 3)
                pack_into("<h", a, source + 200, 99)
                pack_into("<h", b, source + 400, 13)
                pack_into("<h", b, source + 600, 17)
                old = bytes(b)
                self.assertEqual(target_team(a, b, 327), [10, 11, 327])
                change(a, branch=4)
                self.assertEqual(unpack_from("<II", a, source + 1608), (1, 129 if length == 4296 else 131))
                self.assertEqual(unpack_from("<I", a, team + 1612)[0], 130)
                actual = tuple(unpack_from("<h", a, source + pos)[0] for pos in (200, 400, 600, 1620))
                self.assertEqual(actual, (99, 13, 17, 3) if length == 4296 else (99, 0, 0, 1))
                self.assertEqual(bytes(b), old)
                self.assertEqual((len(a), a[turn], a[turn + 268]), (length, 0, 3))
                self.assertEqual(unpack_from("<h", a, team + 600)[0], 327)
                self.assertEqual([unpack_from("<I", a, turn + 84 + i * 32)[0] for i in range(3)],
                                 [1200, 1201, 1202])

    def test_team_preserves_occupied_attacker_slots(self):
        a, b, turn, _ = self.fixture(4296, 0)
        pack_into("<I", a, 80 + 1620, 3)
        pack_into("<h", a, 80 + 400, 99)
        target_team(a, b)
        self.assertEqual(unpack_from("<h", a, 80 + 400), (99,))
        a, b, turn, _ = self.fixture(4296, 0)
        pack_into("<I", a, 80 + 1620, 1)
        previous = bytes(a)
        with self.assertRaisesRegex(ValueError, "formation"):
            target_team(a, b)
        self.assertEqual(bytes(a), previous)

    def test_team_mismatch(self):
        a, b, turn, _ = self.fixture(4296, 0)
        before = bytes(a)
        b[turn + 96] = 0
        with self.assertRaisesRegex(ValueError, "distinct"):
            target_team(a, b)
        self.assertEqual(before, bytes(a))
        with self.assertRaisesRegex(ValueError, "layout"):
            target_team(a, b[:4256])
        a[turn + 287] = 0
        with self.assertRaisesRegex(ValueError, "all-target"):
            target_team(a, b)


class MainlineStorage(TestCase):
    def test_local_import_does_not_need_an_sp_address(self):
        from build import storage

        ir = ("@opening_asset = external constant [8 x i8], align 4\n"
              "@local = global i32 5\n"
              "call void @draw(ptr @opening_asset, ptr @local)\n")
        with self.assertRaisesRegex(ValueError, "opening_asset"):
            storage(ir, {}, "opening")
        self.assertEqual(storage(ir, {"opening_asset": 1234, "local": 6}, "opening"),
                         "@local = global i32 5\ncall void @draw(ptr inttoptr (i32 1234 to ptr), ptr @local)\n")


class CameraCoverage(TestCase):
    def test_tri_groups_and_cameras_have_different_strides(self):
        for scene in range(4):
            first, second = [scene * 5, scene * 4], [scene * 5 + 1, scene * 4 + 1]
            self.assertEqual(tri_view([first, second]), scene)
            self.assertIsNone(tri_view([first]))
        self.assertIsNone(tri_view([[5, 0], [6, 1]]))
        self.assertIsNone(tri_view([[0, 0], [2, 2]]))

    def test_cover_prefers_fewer_passes_then_less_replay(self):
        a, b, c, d = map(Choice, "abcd")
        # Offset 1 is already known. Both remaining cameras can be
        # reached in one pass, with or without replaying the long opener.
        options = {a: {2}, b: {3}, c: {1, 2, 3}, d: {2, 3}}
        cost = {1: 200, 2: 20, 3: 20}
        self.assertEqual(fewest(options, {1}, cost), [d])
        self.assertEqual(fewest(options, {1, 2, 3}, cost), [])
        self.assertEqual(fewest(options, set(), cost), [c])

    def test_terrain_outcome_and_shared_groups(self):
        # One intro and two outcomes. The second terrain reuses outcome
        # 1 without an intro. Equal start/end offsets denote empty groups.
        groups = [0, 1, 2, 2, 2, 3, 3] + [4] * 14
        b = Resource(0, 400, tuple(groups), ((0, 1), (1, 1), (2, 1), (1, 2)), (80, 160, 240, 400))
        options = paths(b)
        self.assertEqual(options, {
            Choice("m0r1", 0, 1): {80, 160},
            Choice("m0r4", 0, 4): {80, 240},
            Choice("m1r1", 1, 1): {160},
        })

        # Awaiting a kill does not select group 4 on its own. The
        # shared attack remains reachable through the ordinary hit.
        data = bytearray(128)
        pack_into("<I", data, 4, 32)
        pack_into("<I", data, 16, 48)
        pack_into("<I", data, 80, 0x10303)
        regular, disabled = scene_paths(data, b)
        self.assertEqual(set(regular), {Choice("m0r1", 0, 1), Choice("m1r1", 1, 1)})
        self.assertEqual(disabled, {240})
        pack_into("<I", data, 80, 0x30303)
        self.assertEqual(scene_paths(data, b), (options, set()))

    def test_additional_groups_do_not_inflate_shot_coverage(self):
        table = (80, 160, 240, 320, 400)
        b = Resource(0, 400, (0,) + (1,) * 20 + (3,), ((0, 1), (1, 1), (2, 1)), table)
        length = dict.fromkeys(table[:-1], 4)
        seen = {80: {0, 2, 3}, 160: {0, 1}, 320: {0, 1, 2, 3}}
        r = coverage(b, {80}, seen, length)
        self.assertEqual((r["clocks"], r["reached_clocks"], r["planned_clocks"]), (9, 3, 4))
        self.assertEqual(r["auxiliary"], [160, 240])
        self.assertEqual(r["auxiliary_unseen"], [240])
        self.assertEqual(r["unexpected"], [320])
        self.assertEqual(r["planned_gaps"], {80: [(1, 1)]})
        self.assertEqual(r["extra_gaps"], {160: [(2, 3)]})
        self.assertEqual(r["gaps"], {80: [(1, 1)], 160: [(2, 3)]})
        self.assertEqual(coverage(b, {80}, {}, length)["missing"], [80])
        with self.assertRaises(ValueError):
            coverage(b, {80}, {80: {0, 1, 2, 4}}, length)

    def test_default_simulation_does_not_inherit_sensitivity_or_rendering_flags(self):
        from unittest.mock import patch
        with patch.dict("os.environ", {"BAKED_NEAR_LAG": "-3", "RNG": "9", "ACTORS_ONLY": "1",
                                       "SIM_CPU_FRACTION": "0.25", "MARKS": "2"}, clear=True):
            self.assertEqual(probe_environment(), {"SIM_CPU_FRACTION": "0.25"})

    def test_actual_clock_holes_survive_repeated_fields(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            data = "".join(f"21,5,ab,160,{t},2,0,1,1,7,fe\n" for t in (0, 1, 1, 4, 5))
            data += "21,5,ab,240,0,3,0,1,1,7,fe\n"
            (path / "routes.csv.gz").write_bytes(compress(data.encode()))
            clocks = events(path, 5)
            self.assertEqual(spans(clocks), {160: (0, 5, 4)})
            self.assertEqual(gaps(clocks, {160: 7}), {160: [(2, 3), (6, 6)]})
            self.assertEqual(events(path, 5, 3), {240: {0}})
            with self.assertRaises(ValueError):
                events(path, 6)

class CutRequests(TestCase):
    def test_member_and_extent(self):
        catalog = {("TCI", 4096, 64): 46, ("TICI", 4096, 64): 11}
        log = b"offline cut 9 TCI 4096 64\nother\noffline cut 13 TICI 4096 64\n"
        self.assertEqual(cut_requests(log, catalog), [[9, "TCI", 46], [13, "TICI", 11]])
        with self.assertRaises(ValueError):
            cut_requests(b"offline cut 11 TCI 4096 65", catalog)


class TextureTrace(TestCase):
    def test_bounded_log(self):
        example = b",".join([b"0"] * 17)
        self.assertEqual(textures([b"total,90,0,0"])["examples"], 0)
        totals = textures([example] * 128 + [b"total,2200,1010,3"])
        self.assertEqual(totals, {"draws": 2200, "unresolved": 1010, "unknown": 3, "examples": 128})
        for rows in ([], [example], [b"total,1,1,0"], [example, b"total,1,1,1"],
                     [b"total,5,0,-2"], [b"1,2", b"total,5,1,0"]):
            with self.subTest(total=rows[-1:] if rows else None):
                with self.assertRaises(ValueError):
                    textures(rows)


class ReceiptIntegrity(TestCase):
    def test_require_the_images_and_logs_requested(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("routes.csv.gz", "roots.csv.gz", "call.ctx", "signature",
                         "stderr", "sheet.jpg", "textures.csv.gz"):
                (folder / name).write_bytes(name.encode())
            for stride in (0, 32):
                for tiles in (False, True):
                    cfg = dict(stride=stride, textures=tiles)
                    row = dict(inputs=cfg, artifacts=artifacts(folder, cfg))
                    self.assertTrue(intact(folder, row))
                    for name, required in (("stderr", True), ("sheet.jpg", bool(stride)),
                                           ("textures.csv.gz", tiles), ("routes.csv.gz", True)):
                        f = folder / name
                        f.write_bytes(b"short")
                        self.assertEqual(intact(folder, row), not required)
                        f.unlink()
                        self.assertEqual(intact(folder, row), not required)
                        f.write_bytes(name.encode())


class OfflineSamplingAndTiming(TestCase):
    def test_offline_clocks(self):
        # Exercise the C++ code used by the probe with artificial request
        # lengths. No disc, EE snapshot, WASM build or audio required.
        import shutil
        import subprocess
        compiler = shutil.which("clang++") or shutil.which("c++")
        if not compiler:
            self.skipTest("C++ compiler unavailable")
        program = r"""
#include <algorithm>
#include <vector>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <cstdlib>
using u32 = uint32_t;
using u16 = uint16_t;
constexpr u32 table = 0x46cd18;
unsigned char directory[8 + 2307 * 4]{};
template <typename T> T ref(u32 p) {
  assert(p >= table && p - table + sizeof(T) <= sizeof(directory));
  T value;
  std::memcpy(&value, directory + p - table, sizeof(T));
  return value;
}
template <typename T> void put(u32 offset, T value) {
  assert(offset + sizeof(T) <= sizeof(directory));
  std::memcpy(directory + offset, &value, sizeof(T));
}
int wait_io, current_frame;
bool verbose;
#define SRWZ_BAKED
#include "baked_waits.hpp"
#include "timing.hpp"
#include "baked_samples.hpp"
int main() {
  // First and final pose on a short wipe. For a longer damage wait
  // include the first held clock, new poses and the regular stride.
  BakedSamples old, all;
  old.stride = all.stride = 32;
  all.horizon = 120;
  for (int t = 1; t <= 72; ++t) {
    u32 time = std::min(t / 2, 5);
    u32 pose = t == 31 ? 90 : t <= 23 ? t / 2 + 1 : 8;
    bool a = old.keep(t, 1, time, pose, false, t >= 10);
    bool b = all.keep(t, 1, time, pose, false, t >= 10);
    assert(a == (t == 1 || (t >= 12 && t <= 22 && !(t % 2)) || t == 54));
    assert(b == (a || t == 11 || t == 31));
  }
  assert(all.keep(73, 2, 5, 90, false, true));
  assert(!all.keep(74, 2, 5, 90, false, true));
  assert(all.keep(75, 2, 6, 90, true, true));
  assert(!all.keep(76, 2, 6, 90, true, true));
  assert(!all.keep(77, 2, 6, 90, true, true));
  assert(all.keep(78, 2, 6, 91, true, true));
  auto &d = disc_timing;
  timing.from_disc = true;
  timing.sizes[1] = 9536;
  timing.sizes[2] = 72096;
  d.request(19, 0, 210000);
  d.face(2);
  d.bank(1, 0);
  assert(wait_io == 0 && d.busy() == 0);
  assert(timing.voice(0, 1, 0) == 46 && timing.voice(0, 2, 0) == 343);
  d.active = true;
  assert(timing.voice(0, 1, 0) == 59 && timing.voice(0, 2, 0) == 334);
  assert(timing.voice(0, 3, 0) == 120);
  timing.lag = -3;
  assert(timing.voice(0, 1, 0) == 56);
  // The second channel follows the first on the same drive. Position
  // comes from the directory, independent of the order of cue numbers.
  auto saved = d;
  timing.have_offsets = true;
  timing.offsets[1] = 1000;
  timing.offsets[2] = 16000;
  assert(timing.voice(0, 1, 0) == 56);
  assert(timing.voice(1, 2, 1) == 326);
  assert(timing.voice(2, 1, 0) == 50);
  d.request(21, 0, 0);
  assert(timing.voice(3, 1, 1) == 56);
  d.face(2);
  assert(timing.voice(4, 1, 0) == 56);
  d.bank(1, 0);
  assert(timing.voice(5, 1, 0) == 56);
  timing.offsets[2] = 20000 * 2048;
  assert(timing.voice(6, 2, 0) == 331);
  d = saved;
  // Measure the next seek from the end of the last request. The two
  // channels share the drive. The boundary applies in both directions.
  for (int direction : {1, -1}) {
    d.last_voice = 20000;
    assert(d.voice_setup((20000 + direction * 14763) * 2048u, 24976) == 12);
    d.last_voice = 20000;
    assert(d.voice_setup((20000 + direction * 14764) * 2048u, 24976) == 17);
    d.last_voice = 20000;
    assert(d.voice_setup((20000 + direction * 16270) * 2048u, 24976) == 17);
  }
  d.voice_setup(20000 * 2048u, 4096);
  assert(d.voice_setup((20002 + 14763) * 2048u, 24976) == 12);
  d.near_lag = -3;
  d.last_voice = -1;
  assert(d.voice_setup(2048, 38000) == 17);
  assert(d.voice_setup(65536, 38000) == 10);
  d.near_lag = 1;
  assert(d.voice_setup(65536, 38000) == 14);
  d.face(1);
  assert(d.voice_setup(65536, 38000) == 17);
  d = saved;
  d.request(25, 0, 0);
  assert(!d.triple && wait_io == (d.stage ? 13 : 12));
  d.request(20, 0, 0);
  assert(wait_io == (d.stage ? 11 : 13));
  d.request(20, 1, 0);
  assert(wait_io == (d.stage ? 11 : 12));
  d.request(19, 0, 170000);
  assert(wait_io == (d.stage ? 11 : 10));
  d.request(19, 0, 210000);
  assert(wait_io == 11);
  // No valid resident directory yet. The last valid pair ends at
  // offset number 2306. Both subranges contribute to the same bank.
  const int fallback = d.stage ? 19 : 21;
  assert(d.bank_polls(1, 999) == fallback);
  put<u16>(2, 306);
  put<u16>(4, 2306);
  constexpr u32 last = 8 + 2304 * 4;
  put<u32>(last, 32768);
  put<u32>(last + 4, 32768 + 37500);
  put<u32>(last + 8, 32768 + 187500);
  // 18 + floor(210000 / 47500 + 187500 / 37500) = 27.
  d.bank(1, 999);
  assert(d.wait_bank == (d.stage ? 19 : 13));
  d.request(19, 0, 570000);
  d.bank(1, 999);
  assert(d.stage || wait_io + 3 + d.wait_bank == 35);
  assert(d.bank_polls(2, 999) == fallback && d.bank_polls(1, 1000) == fallback);
  assert(d.bank_polls(1, ~0u) == fallback && d.bank_polls(1, 0) == fallback);
  put<u32>(last + 4, 32767);
  assert(d.bank_polls(1, 999) == fallback);
  put<u32>(last + 4, 32768 + 187501);
  assert(d.bank_polls(1, 999) == fallback);
  put<u32>(last + 4, 32768);
  put<u32>(last + 8, 0xffffffffu);
  assert(d.bank_polls(1, 999) == fallback);
  put<u32>(last + 8, 32768 + 187500);
  d.request(25, 1024, 0);
  d.request(19, 0, 570000);
  assert(d.bank_polls(1, 999) == 12);
  d.request(25, 0, 0);
  assert(d.bank_polls(1, 999) == fallback);
  for (u32 size : {160000u, 180000u, 230000u}) {
    d.request(22, 0, size);
    assert(wait_io == (size == 160000 ? 6 : size == 180000 ? 7 : 8));
  }
  d.request(24, 0, 0);
  assert(wait_io == 4);
  d.face(3);
  assert(wait_io == 7);
  current_frame += wait_io;
  d.face(2);
  assert(wait_io == 3);
  current_frame += wait_io;
  d.face(1);
  assert(wait_io == (d.stage ? 2 : 1));
  d.bank(1, 0);
  for (int i = 0; i < (d.stage ? 19 : 21); i++)
    assert(d.busy());
  assert(!d.busy());
  d.request(25, 1024, 0);
  assert(d.triple && wait_io == 8);
  d.face(1);
  assert(wait_io == 3);
  d.bank(1, 0);
  for (int i = 0; i < 12; i++)
    assert(d.busy());
  assert(!d.busy());
}
"""
        with TemporaryDirectory() as tmp:
            exe = Path(tmp) / "clocks"
            for flags in ([], ["-DSRWZ_MAINLINE=1"]):
                with self.subTest(flags=flags):
                    subprocess.run([compiler, "-std=c++20", *flags, "-x", "c++", "-", "-I",
                                    str(Path(__file__).resolve().parent), "-o", str(exe)],
                                   check=True, input=program, text=True)
                    subprocess.run([str(exe)], check=True)
