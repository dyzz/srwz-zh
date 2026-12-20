"""Native tests for the SP animation selector, callbacks and indexed records."""

import shutil
import struct
import subprocess
import tempfile
import unittest

from test_turns import compile_test


def compile_decoder(out, level):
    return compile_test(out, level, "demo_replay.c")


def decoder_request(ptr, record, before):
    if len(before) != 4296:
        raise ValueError("invalid pre-decode context")
    return struct.pack("<II", ptr, len(record)) + record + before


@unittest.skipUnless(shutil.which("clang"), "Clang required for the native replay")
class PhaseTests(unittest.TestCase):
    def test_phases(self):
        with tempfile.TemporaryDirectory() as out:
            for level in ("-O0", "-O2"):
                with self.subTest(level=level):
                    subprocess.run(
                        [compile_test(out, level, "phase_cases.c")], check=True
                    )

    def test_packed(self):
        with tempfile.TemporaryDirectory() as out:
            for level in ("-O0", "-O2"):
                with self.subTest(level=level):
                    decode = compile_decoder(out, level)
                    before = b"\x5a" * 4296
                    record = bytearray(16 + 2 * 144 + 32 + 16)
                    record[:4] = bytes((1, 5, 1, 4))
                    record[16] = record[192] = 1
                    record[36] = 1
                    record[48] = 33
                    record[-16:-8] = bytes((0, 1, 0, 7, 0x34, 0x12, 1, 0))

                    def request(raw):
                        return decoder_request(0x1000000, raw, before)

                    ctx = subprocess.check_output([decode], input=request(record))
                    self.assertEqual(len(ctx), 4296)
                    self.assertEqual(ctx[:80], before[:80])
                    self.assertEqual(ctx[4260], 1)
                    self.assertEqual(ctx[4293], 5)
                    self.assertEqual(ctx[116:119], bytes((33, 0, 0)))
                    self.assertEqual(ctx[120:124], struct.pack("<I", 0x1000000 + 60))
                    self.assertEqual(ctx[3344 + 4 : 3344 + 8], bytes((7, 0, 0, 0)))
                    self.assertEqual(
                        ctx[3344 + 84 : 3344 + 88], struct.pack("<I", 0x1234)
                    )
                    self.assertEqual(ctx[3344 + 304 : 4256], before[3344 + 304 : 4256])
                    for pos, bad in [(2, 4), (36, 8), (-15, 7), (-10, 5), (-3, 7)]:
                        modified = record.copy()
                        modified[pos] = bad
                        self.assertEqual(
                            subprocess.run(
                                [decode], input=request(modified)
                            ).returncode,
                            2,
                        )
                    record[-16] = 64
                    record[192] = 4
                    self.assertEqual(
                        subprocess.run([decode], input=request(record)).returncode, 2
                    )
