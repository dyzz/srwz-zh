"""Exercise the saved-report entry point without an ISO or a simulator."""
from contextlib import redirect_stdout
import gzip
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from baked_shadow_audit import compare, main
from test_baked_shadow_layers import track


def fixture(*tracks):
    rows = [r for seq in tracks for r in seq]
    counts = dict(detached=len(rows), visible=len(rows), new=len(rows),
                  paired_owners=0, submitted=16)
    return dict(shadows=rows, counts=counts, n=239, edition="sp", source="scenes/m0r1/239",
                receipt="scene", weapon="script")


def envelope(*tracks):
    return dict(proof=fixture(*tracks), contexts=["solo", "formation"], frames=2200,
                e="sp", asset="script", key="239/m0r1", receipt="scene", roster=[0,1,2],
                goals=[[1,2]], calls=1, visited=[[1,2]], submitted=[[1,2,111,1225,1,1]],
                inputs=dict(sim="build", context="formation", bootstrap="boot", voices="voice",
                            seed=None, format=23, delay=0))


class TestShadowAudit(unittest.TestCase):
    def test_plain_and_gzip_recheck_all_slots(self):
        with TemporaryDirectory() as tmp:
            prior = Path(tmp)/"before.json"
            current = Path(tmp)/"after.gz"
            prior.write_text(json.dumps(envelope(track(6),track(peak=2,left=33))))
            current.write_bytes(gzip.compress(json.dumps(envelope(track())).encode()))
            with redirect_stdout(io.StringIO()) as response:
                status = main([str(current),"--before",str(prior),"--check"])
            item, = json.loads(response.getvalue())["alerts"]
            self.assertEqual((1,5,[6],66), (status,item["slot"],item["coincident"],item["previous"]))
            current.write_bytes(gzip.compress(json.dumps(envelope()).encode()))
            with redirect_stdout(io.StringIO()):
                self.assertEqual(0,main([str(current),"--before",str(prior),"--check"]))

    def test_repacked_offset_can_change_but_not_member(self):
        old = envelope()
        changed = envelope()
        changed["submitted"][0][2] += 256
        self.assertEqual([], compare(changed,old))
        changed["submitted"][0][5] += 1
        with self.assertRaisesRegex(ValueError,"coverage"):
            compare(changed,old)

    def test_reference_and_coverage_must_be_complete(self):
        for change in [dict(e="best"),dict(receipt="unknown"),dict(key="239/m1r1"),
                       dict(frames=2),dict(proof=None),dict(contexts=["other"])]:
            with self.assertRaises(ValueError):
                compare(envelope() | change,envelope())
        data = fixture(track())
        for k in ("visible","paired_owners","new","detached"):
            bad = data | dict(counts=data["counts"] | {k:1})
            with self.assertRaises(ValueError):
                compare(bad)

    def test_empty_and_nonempty_are_distinct(self):
        quiet = envelope() | dict(proof=None, submitted=[])
        self.assertEqual([],compare(quiet,quiet))
        with self.assertRaisesRegex(ValueError,"coverage"):
            compare(quiet,envelope())

    def test_bare_and_terrain(self):
        base = fixture(track(left=79,peak=64))
        self.assertEqual("detached",compare(base)[0]["origin"])
        terrain = dict(edition="sp",receipt="scene",job=dict(n=239),report=base,
                       summary=dict(inputs=envelope()["inputs"]))
        self.assertEqual(5,compare(terrain,terrain)[0]["slot"])
        with self.assertRaisesRegex(ValueError,"terrain"):
            compare(terrain | dict(edition="best"))


if __name__ == "__main__":
    unittest.main()
