"""Reject controlled changes to the offline JP traces. No changes to saved games."""

import json
import sys
from copy import deepcopy
from pathlib import Path
from struct import unpack_from

from check_world import (
    CURSOR,
    FADE,
    MIST_CLOCK,
    PLAY,
    check_rows,
    field,
    image,
    records,
    stages,
)


def change(r, key, offset):
    if key in r:
        r[key] = hex(field(r, key) ^ 1)
    else:
        data = bytearray.fromhex(r["mem"][key])
        data[offset] ^= 1
        r["mem"][key] = data.hex()


def check(root):
    text = image("jp")
    table = stages(text)
    values = [unpack_from("<f", text, a - 0x100000)[0] for a in (0x487AAC, 0x487AA4)]
    cases = {
        "jp": [
            (0x30E8A8, "v0", 0, "jump label"),
            (0x30B8B0, "ra", 0, "handler return address"),
            (0x30C140, "a0", 0, "world pointer"),
            (0x30EBE8, CURSOR, 0, "stage cursor"),
            (0x3018C8, FADE, 22, "mask elapsed"),
            (0x301CC8, MIST_CLOCK, 2, "mist elapsed"),
            (0x30C35C, "t7:1344", 720, "192-byte pose reset"),
            (0x30C410, "t7:1344", 800, "actor restore"),
            (0x30EFC8, "v0", 0, "battle_tick result"),
        ],
        "jp-cross": [
            (0x30EFB0, FADE, 16, "fade endpoints"),
            (0x30EFC8, PLAY, 5, "exit flags"),
            (0x2FD878, "@75a900:10", 7, "playback input"),
        ],
    }
    for case, issues in cases.items():
        folder = root / case
        rows = list(records(folder))
        meta = json.loads((folder / "meta.json").read_text())
        check_rows(rows, meta, table, *values)
        for pc, key, offset, msg in issues:
            inside = False
            for n, r in enumerate(rows):
                if field(r, "pc") == 0x30E88C:
                    inside = field(r, "v0") in (17, 46)
                if field(r, "pc") == pc and (pc != 0x30EBE8 or inside):
                    break
            else:
                raise ValueError(f"missing trace {pc:x}")
            altered = rows.copy()
            altered[n] = deepcopy(r)
            change(altered[n], key, offset)
            try:
                check_rows(altered, meta, table, *values)
            except ValueError as e:
                if msg not in str(e):
                    raise
                print(case, hex(pc), msg, "detected")
            else:
                raise AssertionError(msg)


if __name__ == "__main__":
    check(Path(sys.argv[1]))
