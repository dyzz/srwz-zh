"""Check all target-panel steps in two host builds and the offline inspector."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest

import match
from test_turns import HERE, compile_test

sys.path.insert(0, str(HERE.parent))
from progress import meter_data  # noqa: E402


@unittest.skipUnless(shutil.which("clang"), "Clang required for the panel checks")
class MeterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            cls.replays = [
                subprocess.check_output([compile_test(tmp, level, "meter_cases.c")])
                for level in ("-O0", "-O2")
            ]

    def test_panel(self):
        a, b = self.replays
        self.assertEqual(a, b)
        steps = [list(map(int, line.split())) for line in a.splitlines()]
        self.assertEqual([s[0] for s in steps], list(range(120)))
        self.assertEqual([s[0] for s in steps if s[3]], list(range(36, 66)))
        self.assertEqual(steps[35][4:], [4800, 99, 256, 50, 14, 128])
        self.assertEqual(steps[65][4:], [300, 6, 0, 20, 5, 0])

    @unittest.skipUnless(shutil.which("node"), "Node required for the page model")
    def test_inspector(self):
        data = meter_data(match.rows(match.BATTLE / "data-baseline.tsv"))
        program = """
        const meterStep = require('./meters.js'), data=JSON.parse(process.argv[1]);
        for(let step=0;step<120;step++) {
          const r=meterStep(data,step,[[5000,4800,300],[200,50,20]]);
          console.log(step,r.state,r.time,+r.shake,
            ...r.bars.flatMap(b=>[b.value,b.width,b.color*128]));
        }
        """
        actual = subprocess.check_output(
            ["node", "-e", program, json.dumps(data)], cwd=HERE.parent
        )
        self.assertEqual(actual, self.replays[0])
