"""Index-only review keeps field and aperture identities without images."""
from gzip import decompress
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np

from baked_review import THUMB, artifacts, intact, samples


class SamplingIndex(TestCase):
    def test_native_regions_and_keys(self):
        data = np.zeros(4, dtype=THUMB)
        data["key"][:] = np.arange(32).reshape(4, 8)
        pixels = data["pixels"]
        pixels[1, 0, 39, 1] = 4
        pixels[2, 110, 40, 2] = 3
        pixels[2, 111, 279, 0] = 5
        pixels[3, 111, 280, 3] = 2
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            raw = folder / "fields"
            data.tofile(raw)
            keys = samples(raw, folder, index_only=True)
            self.assertEqual(keys, data["key"].tolist())
            self.assertFalse(raw.exists())
            self.assertFalse((folder / "sheet.jpg").exists())
            index = folder / "samples.csv.gz"
            rows = [s.split(",") for s in decompress(index.read_bytes()).decode().splitlines()]
            self.assertEqual([list(map(int, r[:8])) for r in rows], keys)
            for i, row in enumerate(rows):
                bands = [pixels[i, :, a:b] for a, b in ((0, 40), (40, 280), (280, 320))]
                self.assertEqual(row[8:], [sha256(band.tobytes()).hexdigest() for band in bands])
                self.assertEqual([k for k in range(3) if row[k+8] != rows[0][k+8]], [i-1] if i else [])

            inputs = dict(stride=24, sample_index=True, textures=False)
            for name in ("routes.csv.gz", "roots.csv.gz", "call.ctx", "signature", "stderr"):
                (folder / name).write_bytes(b"test")
            row = dict(inputs=inputs, artifacts=artifacts(folder, inputs))
            self.assertTrue(intact(folder, row))
            (folder / "sheet.jpg").write_bytes(b"different evidence")
            self.assertFalse(intact(folder, dict(row, inputs=dict(inputs, sample_index=False))))
            index.write_bytes(index.read_bytes()[:-1])
            self.assertFalse(intact(folder, row))
            index.unlink()
            self.assertFalse(intact(folder, row))

    def test_truncated_input_is_not_indexed(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            raw = folder / "fields"
            for length in (0, THUMB.itemsize - 1, THUMB.itemsize + 1):
                raw.write_bytes(bytes(length))
                with self.assertRaises(ValueError):
                    samples(raw, folder, index_only=True)
                self.assertTrue(raw.exists())
                self.assertFalse((folder / "samples.csv.gz").exists())
