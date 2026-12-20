"""Trace SP world -> scene cut-ins and actor restores without image sampling."""

import argparse
from pathlib import Path

from capture_world import CURSOR, PLAY, ROOT, V4_STATES, capture

CASES = ["jp", "jp-cross", "jp-start", *map(str, V4_STATES)]
CUTINS = {
    # The world can revisit a stage many times without rebuilding its program.
    0x30AD18: f"s3:1888 {CURSOR} {PLAY}",
    0x30AD30: "@75dc00:2816",
    0x30AD9C: "fp:18",
    0x30AE00: "",
    0x30AE04: "s4:18",
    0x30B048: "v0:32",
    0x30B0B8: "v0:18",
    0x30B128: f"s3:1888 {CURSOR} {PLAY}",
    0x30B1C0: f"s2:1888 {CURSOR} {PLAY}",
    0x30B1D8: "@75dc00:2816",
    0x30B22C: "s4:18",
    0x30B360: "v0:32",
    0x30B3D0: "v0:18",
    0x30B440: f"s2:1888 {CURSOR} {PLAY}",
    # Case, target label, and cursor immediately after the scene handler.
    0x306684: "s5:828",
    0x3066A4: "",
    0x3068C8: "s5:828",
    0x304450: "a0:1888",
    0x304514: "s1:8",
    0x304538: "s2:1888",
    0x304560: "",
    0x3045F8: "s1:8",
    0x3046A0: "a0:1888",
    0x30473C: "s3:8",
    0x30475C: "s0:1888",
    0x304780: "",
    0x304824: "s2:8",
    0x304AB0: "s2:8 s5:1888",
    0x304E10: "s0:1888",
    0x304E48: "s0:1888",
    0x303270: "a0:1048",
    0x303314: "a0:288",
    0x303320: "s1:1048",
    # The world can also switch layers, start a fade, or reset an actor.
    0x30BD88: "s1:1888 s3:1888",
    0x30BDF0: "s1:1888 s3:1888",
    0x30BF68: "t0:1296 a2:32 s0:8 s1:16",
    0x30BF84: "",
    0x30BF8C: "",
    0x30C010: "t0:1296",
    0x30C040: f"s1:1888 {CURSOR}",
}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument(
        "--jp", type=Path, default=ROOT / "work/re1/match/re1b/rt/batch/boot/pre.p2s"
    )
    p.add_argument("--v4", type=Path, default=ROOT / "work/re1")
    p.add_argument("--only", choices=CASES, nargs="+")
    args = p.parse_args()
    for case in args.only or CASES:
        seed = (
            args.jp
            if case.startswith("jp")
            else args.v4 / V4_STATES[int(case)] / "pre.p2s"
        )
        capture(args.out.resolve() / case, args.joined, case, seed, extra=CUTINS)
