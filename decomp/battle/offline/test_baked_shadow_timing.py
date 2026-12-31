import unittest

from baked_shadow_timing import confirm, first_paint, render_fields, review, turn_fields
from test_baked_rear_ground import trace


class Timing(unittest.TestCase):
    def test_last_dispatch_can_precede_last_selected_field(self):
        calls = [(1408, 1, 1, 313), (1409, 1, 1, 313)]
        windows = [(1, 1, 313, 313)]
        stats = dict(first=99, last=1411, frames=1313)
        self.assertEqual(turn_fields(iter(calls), iter(windows), stats),
                         ([1408, 1409, 1410, 1411], [1412]))
        self.assertEqual(turn_fields(calls, windows, stats, adaptive=False), ([1408, 1409], []))
        for bad in (dict(first=99, last=1411, frames=1312),
                    dict(first=99, last=1408, frames=1310),
                    dict(first=1409, last=1411, frames=3)):
            with self.assertRaises(ValueError):
                turn_fields(calls, windows, bad)

    def test_hold_at_end_of_route(self):
        # A final clock can be dispatched for many fields. All of them
        # contribute, including the final three reconstructed displays.
        calls = [(t, 1, 1, 313) for t in range(1195, 1410)]
        windows = [(1, 1, 313, 313)]
        self.assertEqual(render_fields(calls, windows), list(range(1195, 1413)))
        self.assertEqual(render_fields(calls, windows, adaptive=False), list(range(1195, 1410)))

    def test_tail_crosses_camera_without_joining_unrelated_calls(self):
        calls = [(5, 1, 3, 4), (5, 1, 3, 4), (6, 1, 3, 5),
                 (7, 1, 4, 0), (10, 2, 3, 4), (17, 1, 3, 4)]
        self.assertEqual(render_fields(calls, [(1, 3, 4, 5)]),
                         [5, 6, 7, 8, 9, 17, 18, 19, 20])
        with self.assertRaises(ValueError):
            render_fields(calls, [(1, 3, 6, 6)])

    def test_capture_late_in_held_clock(self):
        a = [(0, 7, 120, 0), (1, 7, 121, 0), (2, 7, 122, 99)]
        b = [(0, 7, 0, 0), (1, 7, 0, 0), (2, 7, 122, 99)]
        old, new = confirm(a, b)
        self.assertEqual((old["early_fields"], old["early_clocks"], new["actor"]), (2, 1, (2, 7)))
        for row in [(1, 7, 1, 0), (1, 7, 0, 20), (1, 8, 0, 0), (3, 7, 0, 0)]:
            with self.assertRaises(ValueError):
                confirm(a, [b[0], row, b[2]])
        with self.assertRaises(ValueError):
            confirm(a, [b[0], b[1], (2, 7, 0, 99)])

    def test_missing_entry_or_field(self):
        for seq in ([], [(1, 2, -1, 0)], [(1, 0, 0, 0), (3, 1, 0, 0)]):
            with self.assertRaises(ValueError):
                first_paint(seq)
        with self.assertRaises(ValueError):
            confirm([(1, 1, 5, 0)], [(1, 1, 0, 0)])
        confirm([(1, 1, 5, 0)], [(1, 1, 0, 0)], expected_entry=False)

    def test_different_routes_count_once_each(self):
        row = dict(edition="sp", n=5, weapon="same", source="one", receipt="first", shadows=trace())
        result = review([row, dict(row, source="two", receipt="second")])
        self.assertEqual(result["counts"]["leads"], 2)
        with self.assertRaises(ValueError):
            review([row, row])


if __name__ == "__main__":
    unittest.main()
