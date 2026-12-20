"""Negative controls for captured JP menu ticks. Only deep copies are modified."""

import argparse
import copy
import gzip
import json
import tempfile
from collections import Counter
from pathlib import Path
from unittest import TestCase

from capture_menu import DIAG, FRAME, image
from check_menu import DISPATCH, TICK, check_arrow, check_tick, oracle
from check_setup import SetupReplay, field, mem, part, setup_oracle


def find_tick(path, marker):
    with gzip.open(path.with_suffix(".jsonl.gz")) as f:
        tick = []
        for line in f:
            row = json.loads(line)
            pc = field(row, "pc")
            if pc == TICK:
                tick = [row]
            elif tick:
                tick.append(row)
                if pc == 0x432080:
                    if any(field(r, "pc") == marker for r in tick):
                        return tick
                    tick = []
    raise ValueError(f"{path.stem}: missing tick containing {marker:#x}")


def exercise(folder):
    test = TestCase()
    disc = image("jp")
    with tempfile.TemporaryDirectory() as tmp:
        menu = oracle(tmp)
        setup = setup_oracle(tmp)

        def mutation(case, marker, pc, key, offset, error):
            path = folder / "jp" / (case + ".json")
            meta = json.loads(path.read_text())
            cfg = int(meta["cfg"], 16)
            model = SetupReplay(setup, path, cfg, disc)
            original = find_tick(path, marker)

            def check(group):
                if case == "history":
                    model.check_history(group, False)
                elif case == "view_right":
                    check_arrow(group)
                elif case in ("start", "reject_21"):
                    model.check_validate(group)
                elif case == "clear_start":
                    earlier = find_tick(path, 0x411790)
                    model.check_clear(earlier)
                    model.check_validate(group)
                elif case in ("tri_first", "clear_first"):
                    model.check_clear(group)
                else:
                    check_tick(
                        menu, group, meta["menu"], f"@{cfg:x}:158", Counter(), ()
                    )

            check(original)
            changed = copy.deepcopy(original)
            row = part(changed, pc)
            if offset is None:
                row[key] = hex(field(row, key) ^ 1)
            else:
                name = key.format(cfg=cfg)
                data = bytearray(mem(row, name))
                data[offset] ^= 1
                row["mem"][name] = data.hex()
            with test.assertRaisesRegex(ValueError, error):
                check(changed)
            print(case, hex(pc), error, "detected")

        mutation("items", TICK, DISPATCH, "v0", None, "indirect call target")
        mutation("items", TICK, 0x431F84, FRAME, 381, "copied")
        mutation("view_right", 0x416E34, 0x416E3C, "v0", None, "arrow rejects focus")
        mutation(
            "clear_first",
            0x411790,
            0x411790,
            "ra",
            None,
            "position-specific clear caller",
        )
        mutation(
            "clear_first", 0x411790, 0x40F810, "a0", None, "clear callees and arguments"
        )
        mutation(
            "clear_start",
            0x410260,
            0x410260,
            "@{cfg:x}:1272",
            68,
            "cleared setup at confirmation",
        )
        mutation("tri_first", 0x411790, 0x411814, "v1", None, "leader index")
        mutation("tri_first", 0x411790, 0x432DC0, "a1", None, "default slot arguments")
        mutation(
            "tri_first", 0x411790, 0x411840, "@{cfg:x}:158", 68, "clear before rebuild"
        )
        mutation(
            "history", 0x413210, 0x413388, "@{cfg:x}:3876", 3868, "history writeback"
        )
        mutation(
            "start", 0x410260, 0x42F9B4, "@{cfg:x}:1272", 318, "final battle request"
        )
        mutation("reject_21", 0x410260, 0x42F9B4, "v0", None, "validation return")
        mutation("reject_21", 0x410260, 0x42F9B4, DIAG, 3, "final diagnostic")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    exercise(p.parse_args().folder)
