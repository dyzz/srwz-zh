"""Validate the target layout and exercise the matched timeline planner natively."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def compile_planner(out, level, *, replay):
    src = "turn_replay.c" if replay else "turn_cases.c"
    return compile_test(out, level, src)


def compile_test(out, level, src):
    program = Path(out) / (src[:-2] + level)
    subprocess.run(
        [
            "clang",
            "-std=c11",
            "-I.",
            "-Ibattle",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-Wno-sign-compare",
            "-Wno-unused-parameter",
            "-Wno-int-to-pointer-cast",
            "-fno-strict-aliasing",
            "-ffp-contract=off",
            level,
            "tests/" + src,
            "-o",
            str(program),
        ],
        cwd=HERE,
        check=True,
    )
    return program


@unittest.skipUnless(
    shutil.which("clang"), "Clang required for the EE layout and native checks"
)
class TurnTests(unittest.TestCase):
    def test_ee_layout(self):
        subprocess.run(
            [
                "clang",
                "--target=mipsel-none-elf",
                "-fforce-enable-int128",
                "-std=c11",
                "-I.",
                "-Ibattle",
                "-fsyntax-only",
                "tests/battle_layout.c",
            ],
            cwd=HERE,
            check=True,
        )

    def test_plans(self):
        with tempfile.TemporaryDirectory() as out:
            for level in ("-O0", "-O2"):
                with self.subTest(level=level):
                    subprocess.run(
                        [compile_planner(out, level, replay=False)], check=True
                    )
                    replay = compile_planner(out, level, replay=True)
                    # Use a nonzero table to check that unused rows and reserved
                    # bytes round trip. No EE pointer is valid on the host.
                    blob = (0x5A2C30).to_bytes(4, "little") + bytes(4296)
                    before = b"\x5a" * 2816
                    table = subprocess.check_output([replay], input=blob + before)
                    self.assertEqual(len(table), 2816)
                    self.assertEqual(table[468 + 12], 3)
                    self.assertEqual(table[468 + 13 : 2808], before[468 + 13 : 2808])
                    self.assertEqual(table[2808:], (2).to_bytes(8, "little"))
                    bad = bytearray(blob + before)
                    bad[4 + 4256] = 4
                    self.assertEqual(subprocess.run([replay], input=bad).returncode, 2)
