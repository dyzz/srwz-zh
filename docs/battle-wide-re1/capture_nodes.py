"""Trace live EE object transitions in normal SP playback. No EE writes."""

import argparse
from pathlib import Path

from capture_world import ROOT, capture

CASES = ["jp", "jp-circle", "jp-cross", "jp-start"]
NODES = {
    0x2ED500: "@757a50:2736",
    0x2ED560: "v0:304",
    0x306C60: "a0:304 a1:16",
    0x306D10: "v0:304",
    0x3022F0: "a0:1296 @69be90:192",
    0x302448: "s0:1296",
    0x2FE810: "a0:156",
    0x2FE870: "s1:156 s0:8",
    0x2FE880: "",
    0x2FE8BC: "",
    0x2FE8D0: "",
    0x2FE8EC: "s1:156",
    0x2FE8F4: "s1:156",
    0x2ED460: "@75dc00:2816 @75e730:12",
    0x2ED4B0: "@75dc00:2816 @75e730:12",
    0x2ED4A8: "",
    0x2ED4EC: "",
}

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument(
        "--jp", type=Path, default=ROOT / "work/re1/match/re1b/rt/batch/boot/pre.p2s"
    )
    p.add_argument("--only", choices=CASES, nargs="+")
    args = p.parse_args()
    for case in args.only or CASES:
        capture(args.out.resolve() / case, args.joined, case, args.jp, extra=NODES)
