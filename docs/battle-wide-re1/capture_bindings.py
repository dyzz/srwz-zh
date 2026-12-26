"""Observe part creation and scene command 24 from normal SP settings to return."""

import argparse
from pathlib import Path

from capture_world import ROOT, V4_STATES, capture

# Record actual staging bytes after the last store in the type 129 path.
# At the common join v1 need not be a valid pointer for the other types.
ACTORS = 0x685C80
STAGING = [
    ACTORS + side * 5312 + 48 + member * 1296 + 944
    for side in range(2)
    for member in range(4)
]
TIMELINE = "@75dc00:2816"
POINTS = {
    0x2FEEA0: "a0:288 a1:16 @75e6fc:4",
    0x2FEEF0: "a0:1028",
    0x2FEEFC: "s6:468",
    0x2FEF34: "s5:1048",
    0x2FEF84: "v0:664",
    0x2FFCA0: "",
    0x2F2FE0: "a1:12",
    0x2FEFF8: "s0:512",
    0x2FF000: "s0:512 s5:1048",
    0x2FF040: "v0:12",
    0x2FF050: "a0:16",
    0x2FF094: "s0:512",
    0x2EEFC4: "v0:304",
    0x2FF1DC: "s4:8 v1:960",
    0x2FF2A8: "s4:1284",
    0x306C60: "a0:304 a1:16",
    0x306D10: "v0:304",
    0x2FF320: "s0:512 " + " ".join(f"@{a:x}:12" for a in STAGING),
    0x2FF328: "s0:512",
    0x2F3248: "s0:64",
    0x2F3278: "s1:264",
    0x2FF338: "",
    0x3057B0: f"a0:2048 {TIMELINE} @{ACTORS:x}:36 @{ACTORS + 5312:x}:36",
    0x3057F8: "s1:304 v0:468",
    0x3059A8: "a2:304",
    0x305A2C: "s2:2048",
    0x305B7C: "v0:16",
    0x305BD4: "v0:16",
    0x305E80: "t3:32",
    0x2F1BF0: "a0:672 a1:11",
    0x2F1F10: "s2:11",
    0x2F1F38: "",
    0x306204: "s2:2048",
}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument(
        "--jp", type=Path, default=ROOT / "work/re1/match/re1b/rt/batch/boot/pre.p2s"
    )
    p.add_argument("--v4", type=Path, default=ROOT / "work/re1")
    p.add_argument("--only", nargs="+", choices=["jp", *map(str, V4_STATES)])
    args = p.parse_args()
    seeds = {
        "jp": args.jp,
        **{str(k): args.v4 / v / "pre.p2s" for k, v in V4_STATES.items()},
    }
    for case in args.only or seeds:
        capture(
            args.out.resolve() / case,
            args.joined,
            case,
            seeds[case],
            extra=POINTS,
            world=False,
        )
