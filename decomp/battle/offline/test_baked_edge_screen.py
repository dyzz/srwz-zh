"""Envelope checks for the quick, single-aperture review queue."""
from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import unittest

from baked_entrance import cached
from baked_edge_screen import candidates, edge_rows, scan, selected
from baked_review import digest


def row(f, x=464, side="R", tag=509, power=126, area=444):
    pixels = dict(R=(0, area, 0), L=(area, 0, 0), C=(0, 0, area),
                  B=(area, area, 0), N=(0, 0, 0))[side]
    p = ",".join(map(str, (*pixels, power if any(pixels) else 0)))
    return f"{f},{tag},1000,128,0,0,0,{x},{f * -9},4,3,{p}\n".encode()


def raw(lines):
    return b"".join(lines) + f"end,{len(lines)},{len(lines)}\n".encode()


def find(xs=(464, 464, 464), *, edit=None, times=None, **limits):
    items, clocks = [], {}
    for i, x in enumerate(xs):
        for f in [2*i+1, 2*i+2]:
            items.append(edit(f) if edit else row(f, x))
            clocks[f] = times(f) if times else (16, 20, i+73)
    pts, _ = edge_rows(raw(items), len(items))
    return list(candidates(pts, clocks, **limits))


class Preselection(unittest.TestCase):
    def test_later_camera_can_leave_a_foot_on_the_right(self):
        event, = find()
        self.assertEqual((event['scene'], event['first'], event['last']), (20, 73, 75))
        self.assertEqual(event['windows'], [[73, 75, 1, 6, 'right', 464, 464, 444, 126]])

    def test_short_hold_is_found_after_a_moving_approach(self):
        event, = find([320, 390, 460, 464, 464, 464, 464])
        self.assertEqual(event['first'], 73)
        self.assertEqual(event['windows'][0][:4], [76, 79, 7, 14])

    def test_moving_drift_is_total(self):
        self.assertTrue(find([0, 1, 3]))
        self.assertFalse(find([0, 2, 4, 6]))
        self.assertEqual(len(find([0, 1, 3, 4])[0]['windows']), 2)

    def test_never_merge_different_people_or_sides(self):
        self.assertFalse(find(edit=lambda f: row(f, tag=100+int(f>=4))))
        for side in "LCBN":
            self.assertFalse(find(edit=lambda f: row(f, side=side if f == 4 else 'R')))
        self.assertEqual(find(edit=lambda f: row(f, side='L'))[0]['windows'][0][4], 'left')

    def test_threshold_and_gaps(self):
        for k in ('power', 'area'):
            self.assertFalse(find(edit=lambda f: row(f, **{k: 7 if f == 4 else 8})))
            self.assertTrue(find(edit=lambda f: row(f, **{k: 8})))
        self.assertFalse(find(times=lambda f: (1, 1, 10)))
        self.assertFalse(find(times=lambda f: (1, 1 + int(f>2), (f-1)//2)))
        self.assertFalse(find(times=lambda f: (1 + int(f>2), 1, (f-1)//2)))
        self.assertFalse(find(times=lambda f: (1, 1, (f-1)//2 + int(f>2))))
        self.assertFalse(find(times=lambda f: (1, 1, 6-f)))

    def test_truncated_and_ambiguous(self):
        with self.assertRaises(ValueError):
            edge_rows(row(1), 1)
        with self.assertRaises(ValueError):
            edge_rows(raw([row(1), row(1)]), 2)
        with self.assertRaises(ValueError):
            find(motion=-1)
        with self.assertRaises(ValueError):
            find(fields=0)

    def test_receipt_and_reference_decoder(self):
        with TemporaryDirectory() as d:
            path = Path(d)
            art = {}
            receipt = dict(frames=10, end=1, artifacts=art,
                           inputs=dict(edge_cache=True, ground=True, format=23))
            sample = raw([row(f, side=side) for f, side in enumerate('CNLRRRRRRB', 1)])
            roots = ''.join(f"{f},1,2,{f//2},0,0,0,0,0\n" for f in range(1, 11))
            for name, payload in [('bodies', sample), ('roots', roots.encode())]:
                file = path / (name+'.csv.gz')
                file.write_bytes(gzip.compress(payload))
                art[file.name] = digest(file.read_bytes())
            count, points, clocks, visits = scan(path, receipt)
            full, timeline = cached(path, receipt)
            self.assertEqual(count, 10)
            self.assertEqual(clocks, timeline)
            self.assertEqual(points, {k:p for k,p in full.items() if selected(p)})
            self.assertEqual(visits[0]['windows'][0][:2], [2, 4])
            for name in art:
                with self.assertRaises(ValueError):
                    scan(path, dict(receipt, artifacts={**art, name:"changed"}))
            with self.assertRaises(ValueError):
                scan(path, dict(receipt, end=0))
            with self.assertRaises(ValueError):
                scan(path, dict(receipt, frames=8))


if __name__ == "__main__":
    unittest.main()
