"""The exhaustive compressor shares one match search between its nine passes; the stream must not show it."""
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from srwz import codec


@unittest.skipUnless(codec._rust_compressor_path().is_file(), "requires the built Rust compressor")
class ExhaustiveCompressorTests(unittest.TestCase):
    def payload(self, data, bias, prefix=0):
        return codec._worker_request(codec._rust_compressor_path(), 1, data, window_size=4096, min_match_length=2,
                                     search_chain=codec.MAXIMUM_MATCH_CHAIN, prefix_size=prefix, lazy_bias=bias)

    def test_the_result_is_the_shortest_of_the_nine_single_passes(self):
        rng = random.Random(20261226)
        words = [bytes(rng.randrange(256) for _ in range(rng.randrange(2, 24))) for _ in range(60)]
        samples = [b"\0", bytes(20000), b"".join(rng.choice(words) for _ in range(4000)),
                   bytes(rng.choice(b"ab\0") for _ in range(9000))]
        for data in samples:
            for prefix in (0, len(data) // 3):
                with self.subTest(size=len(data), prefix=prefix):
                    passes = [self.payload(data, bias, prefix) for bias in range(9)]
                    best = min(passes, key=lambda payload: (len(payload), payload))
                    self.assertEqual(self.payload(data, None, prefix), best)
                    self.assertEqual(self.payload(data, None, prefix), best)


if __name__ == "__main__":
    unittest.main()
