"""Run native tests for the scalar reference path, independently of MWCC."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


@unittest.skipUnless(
    shutil.which("clang"), "host Clang needed for the scalar reference"
)
class ScalarMathTests(unittest.TestCase):
    def test_transforms_and_keys(self):
        sources = ["tests/ee_math.c"] + [
            "battle/" + unit + ".c"
            for unit in (
                "combine_matrix",
                "apply_color",
                "transform_point",
                "blend_key",
            )
        ]
        with tempfile.TemporaryDirectory() as d:
            program = Path(d) / "test-math"
            for level in ("-O0", "-O2"):
                with self.subTest(level=level):
                    subprocess.run(
                        [
                            "clang",
                            "-std=c11",
                            "-I.",
                            "-Ibattle",
                            "-Wall",
                            "-Wextra",
                            "-Werror",
                            "-fno-strict-aliasing",
                            "-ffp-contract=off",
                            level,
                            *sources,
                            "-o",
                            str(program),
                        ],
                        cwd=HERE,
                        check=True,
                    )
                    subprocess.run([program], cwd=d, check=True)
