"""Drive the control part of player.c with the game's own music layer on the host.

Both sides are compiled verbatim: native/music_control.c, which test_vocal_native_control.py
proves equal to the original machine code, and the marked part of player.c. Only the read of
the current song and the call address of the sequence server are redirected.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools/special_disc/vocal_bgm"


class VocalControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which(os.environ.get("CC", "cc"))
        if compiler is None:
            raise unittest.SkipTest("host C compiler required")
        tmp = tempfile.TemporaryDirectory(prefix="vocal-control-test-")
        cls.addClassCleanup(tmp.cleanup)
        out = Path(tmp.name)
        player = (SOURCE / "player.c").read_text()
        constants = player[player.index("/* What the game last asked for"):player.index("/* ---- stream core")]
        control = player[player.index("static int native_guard;"):player.index("/* ---- end of control ---- */")]
        song = "*(volatile unsigned char*)0x5dbb98"
        assert song in control
        table = "*(const char*volatile*)0x4ed188"
        assert table in control
        control = control.replace(song, "current_song").replace(table, "file_table")
        (out / "control-under-test.inc").write_text(constants + control)
        cls.binary = out / "control-test"
        subprocess.run([compiler, "-O1", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        "-I", str(out), "-I", str(SOURCE / "native"), str(SOURCE / "native/music_control.c"),
                        str(ROOT / "tests/fixtures/vocal_control_host.c"), "-o", str(cls.binary)],
                       check=True, capture_output=True, text=True)

    def run_case(self, name):
        result = subprocess.run([str(self.binary), name], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


def _case(name):
    def test(self):
        self.run_case(name)
    return test


for _name in ("fade_out", "fade_in", "pause", "pause_while_loading", "fallback", "cues", "no_music_file", "late_file_table"):
    setattr(VocalControlTests, "test_" + _name, _case(_name))

if __name__ == "__main__":
    unittest.main()
