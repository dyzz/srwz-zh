"""Reject altered copies of the normal-viewer captures. Never modify a trace file."""

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

from check_bindings import (
    BindingReplay,
    CUES,
    Frame,
    PART,
    check_cues,
    check_part,
    field,
    pc,
    records,
)


def sample(path, entry, stop, watch):
    batch = []
    for r in records(path):
        if pc(r) == entry:
            batch = [r]
        elif batch:
            batch.append(r)
            if pc(r) == stop:
                if any(pc(t) == watch for t in batch):
                    return batch
                batch = []
    raise ValueError("missing sample")


def check(folder):
    path = folder / "471"
    meta = json.loads((path / "meta.json").read_text())
    part = sample(path, PART, 0x2FF338, 0x2FF1DC)
    cue = sample(path, CUES, 0x306204, 0x2F1BF0)
    actor = next(field(r, "v1") for r in part if pc(r) == 0x2FF1DC)
    with tempfile.TemporaryDirectory() as d:
        engines = [BindingReplay(d, "-O2")]
        for fn, group, mutations in (
            (
                check_part,
                part,
                [
                    (0x2FEEF0, "a0:1028", 4, "resolved header"),
                    (0x2FEF84, "v0:664", 6, "camera inherits"),
                    (0x2FF040, "a1", 0, "parent index"),
                    (0x2FF050, "a0", 0, "selected parent"),
                    (0x2FF094, "s0:512", 8, "copy parent tags"),
                    (0x2FF1DC, "v1", 0, "actor staging destination"),
                    (0x2FF2A8, "s4:1284", 1280, "shadow dimensions"),
                    (0x306D10, "v0:304", 8, "shadow inherited tags"),
                    (0x2F3278, "s1:264", 80, "native part"),
                    (0x2F3278, "s1:264", 248, "key positions"),
                    (0x2FF320, f"@{actor + 944:x}:12", 2, "signed actor placement"),
                ],
            ),
            (
                check_cues,
                cue,
                [
                    (0x3057F8, "s1", 0, "cue turn and action"),
                    (0x305A2C, "s2:2048", 1056 + 84, "speaker table"),
                    (0x2F1BF0, "a3", 0, "native cue"),
                    (0x2F1BF0, "t2", 0, "native cue"),
                    (0x2F1F10, "v0", 0, "dialogue result"),
                    (0x305E80, "t3:32", 4, "native cue"),
                    (0x306204, "s2:2048", 826, "advance command"),
                ],
            ),
        ):

            def verify(rows):
                fn(Frame(rows, meta), engines, Counter(), [], sha256())

            verify(group)
            for at, key, pos, why in mutations:
                rows = group.copy()
                after = False
                for i, r in enumerate(group):
                    if pc(r) == 0x2FF1DC:
                        after = True
                    if pc(r) == at and (at != 0x2FF320 or after):
                        break
                else:
                    raise ValueError("missing trace site")
                r = rows[i] = deepcopy(r)
                if ":" in key:
                    patch = bytearray.fromhex(r["mem"][key])
                    patch[pos] ^= 1
                    r["mem"][key] = patch.hex()
                else:
                    r[key] = hex(field(r, key) ^ 1)
                try:
                    verify(rows)
                except ValueError as e:
                    if why not in str(e):
                        raise
                    print(hex(at), key, why, "detected")
                else:
                    raise AssertionError(why)


if __name__ == "__main__":
    check(Path(sys.argv[1]))
