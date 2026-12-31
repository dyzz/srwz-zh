"""Ground visibility must survive both rear slots being occupied."""
import struct
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from baked_paths import Choice
from baked_shadow_roster import Binding, bindings, formation, plan, tags, verify_roster


def mounted(actors=(1, 2, 0), shadows=(1, 2, 2)):
    return tuple(Binding(i, kind, 1, member, 24 * i)
                 for i, (kind, member) in enumerate(
                     [(130, m) for m in shadows] + [(128, m) for m in actors], 1))


def state(size, side=0, mode=0):
    raw = bytearray(size)
    base = 80 if size == 4296 else 64
    turn = base + 3264
    team = base + 1628 * (side ^ 1)
    struct.pack_into("<I", raw, turn + 276, side)
    struct.pack_into("<I", raw, turn + 268, 3)
    struct.pack_into("<I", raw, team + 1620, 3)
    for i in range(2):
        struct.pack_into("<I", raw, base + 1608 + 1628 * (side ^ i), int(not mode & (2 >> i)))
    raw[turn + 287] = 1
    for i in range(3):
        raw[turn + 64 + 32 * i] = (i + 1) % 3
        struct.pack_into("<h", raw, team + 200 * (i + 1), 320 + i)
    return raw, turn


class Roster(TestCase):
    def test_duplicate_escort_missing_leader(self):
        self.assertEqual(tags(mounted()), ("duplicate", "unpaired", "leader", "pattern", "excess", "rear"))
        self.assertEqual(tags(mounted(shadows=(1, 2, 0))), ("rear",))
        self.assertEqual(tags(mounted(shadows=())), ())

    def test_duplicate_alone_is_inconclusive(self):
        self.assertEqual(tags(mounted(actors=(0,), shadows=(0, 0))), ("duplicate", "excess"))
        self.assertNotIn("pattern", tags(mounted(shadows=(0, 2, 2))))
        self.assertIn("unpaired", tags(mounted(shadows=(0, 2, 2))))
        self.assertNotIn("leader", tags((Binding(1, 130, 0, 1, 24), Binding(2, 128, 1, 0, 40))))

    def test_track_offsets_remain_distinct(self):
        buf = bytearray(80)
        buf[1] = 1
        for pos in (16, 32):
            buf[pos + 1] = 130
            buf[pos + 4:pos + 6] = bytes((1, 2))
        with patch("baked_shadow_roster.tracks", return_value=[(-1, 4, 12), (5, 16, 32), (6, 32, 48)]):
            (_, row), = bindings(buf, SimpleNamespace(table=[0, 80]))
        self.assertEqual([x.track for x in row], [6, 7])
        self.assertEqual([x.offset for x in row], [16, 32])

    def test_keep_shared_camera_in_each_terrain(self):
        a, b = Choice("m0r1", 0, 1), Choice("m2r1", 2, 1)
        items = [(0, 1), (0, 1)]
        groups = [int(i > 1) + int(i > 11) for i in range(21)]
        block = SimpleNamespace(table=[0, 8], groups=groups, items=items)
        with patch("baked_shadow_roster.bindings", return_value=[(0, mounted())]), \
                patch("baked_shadow_roster.scene_paths", return_value=({a: {0}, b: {0}}, set())):
            _, result = plan(bytes(8), block, priority_only=True)
        self.assertEqual(result, {a: {(1, 0)}, b: {(11, 0)}})

    def test_three_distinct_hits_on_both_layouts(self):
        for size in (4256, 4296):
            for side in (0, 1):
                for mode in range(4):
                    raw, turn = state(size, side, mode)
                    self.assertEqual(verify_roster(raw, mode, 322), [320, 321, 322])
                    self.assertFalse(formation(raw)["eligible"])
                    with self.assertRaises(ValueError):
                        verify_roster(raw, mode ^ 1, 322)
                    with self.assertRaises(ValueError):
                        verify_roster(raw, mode, 321)
                    raw[turn + 64] = 0
                    with self.assertRaises(ValueError):
                        verify_roster(raw, mode, 322)

    def test_only_expand_single_capture_of_all_target_attack(self):
        raw, turn = state(4296)
        raw[turn + 268] = 1
        self.assertTrue(formation(raw)["eligible"])
        for flag in (284, 285, 287):
            raw[turn + flag] ^= 1
            self.assertFalse(formation(raw)["eligible"])
            raw[turn + flag] ^= 1
        with self.assertRaises(ValueError):
            formation(raw[:-1])
