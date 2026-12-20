"""Exercise the ARMSX2 helper checker with altered in-memory trace copies."""

from collections import Counter
import json
from pathlib import Path
import sys
import tempfile

from check_helpers import (
    CACHE,
    PORT,
    DECODER,
    N,
    POOLS,
    Helpers,
    Replay,
    records,
    field,
    pool_chunks,
)


def check(root):
    _, header, tags, _ = POOLS[0x2ED0C8]
    head, a, b, c, d = pool_chunks(header, tags)
    changes = [
        (0x2ED0C8, head, 28, "free list sentinels"),
        (0x2ED0C8, a, 0, "free list links"),
        (0x2ED0C8, b, 4, "free list links"),
        (0x2ED0C8, c, 8, "free list links"),
        (0x2ED0C8, d, N * 3 - 1, "free list links"),
        (0x30F1D8, "sp:96", 33, "resolved file name"),
        (0x307FB4, "s1:1028", 1026, "world cursor"),
        (0x174C80, CACHE, 1, "cache hit"),
        (0x174374, "v0:2", 0, "slot number"),
        (0x174480, "a1:24", 6, "tile descriptor"),
        (0x182058, PORT, 120, "portrait counters"),
        (0x182058, PORT, 128, "portrait counters"),
        (0x1822F8, DECODER, 88, "decoder status"),
        (0x4453B0, "s0:6", 5, "packed action"),
        (0x448930, "a2:84", 32, "action flag"),
        (0x448B10, "t8:32", 24, "hit kind"),
        (0x300710, "s5:32", 24, "root command hit"),
        (0x30073C, "@68b5b8:4", 0, "feedback gate"),
        (0x30075C, "@4cafd4:18", 12, "channel timings"),
        (0x300784, "@625308:14", 1, "channel levels"),
    ]
    rows = list(records(root))
    info = json.loads((root / "meta.json").read_text())
    counts = Counter()
    with tempfile.TemporaryDirectory() as folder:
        engines = [Helpers(folder, opt) for opt in ("-O0", "-O2")]
        baseline = Replay(engines, info, rows).verify()
        for pc, name, off, expected in changes:
            index = next(i for i, r in enumerate(rows) if field(r, "pc") == pc)
            record = rows[index]
            b = bytearray.fromhex(record["mem"][name])
            # The intermediate 32-bit order carries feedback in bit 3.
            b[off] ^= 8 if pc == 0x448930 else 1
            changed = dict(record, mem={**record["mem"], name: b.hex()})
            try:
                Replay(
                    engines, info, rows[:index] + [changed] + rows[index + 1 :]
                ).verify()
            except ValueError as error:
                if expected not in str(error):
                    raise
                counts[expected] += 1
            else:
                raise AssertionError(f"missed {pc:#x} {name} +{off}")
        if Replay(engines, info, rows).verify() != baseline:
            raise AssertionError("trace input changed")
    print(sum(counts.values()), "alterations correctly rejected", dict(counts))


if __name__ == "__main__":
    check(Path(sys.argv[1]) / "jp_feedback")
