"""Damage copies of real waiting-skip events and check the first failing invariant."""

import argparse
from collections import Counter
from pathlib import Path
import tempfile
from types import SimpleNamespace

import check_mainline as check


def mutations(key):
    pc = check.addresses(key)
    world = pc["active_battle"]
    ctx = 0x5239B0 + (0x800 if key == "best" else 0)
    ctrl = check.memory(pc["playback"], 8)
    fade = world + 14656
    clock = check.memory(fade + 288, 24)
    tick = pc["battle_tick"]
    mask = pc["tick_fade"]
    return [
        (check.STATE, "v0", 0, "application dispatch"),
        (
            pc["open_animation"],
            check.memory(ctx + 4240, 14),
            6,
            "animation mode C replay",
        ),
        (pc["start_battle"], ctrl, 0, "reset playback"),
        (pc["battle_drive"], check.memory(pc["playback_phase"], 4), 0, "driver entry"),
        (pc["read_playback"], ctrl, 6, "playback continuity"),
        (
            pc["read_playback"],
            check.memory(pc["battle_keys"], 4),
            2,
            "requested pad input",
        ),
        (tick, ctrl, 3, "read_playback C replay"),
        (tick + 0xDC, check.memory(world + 1026, 1), 0, "world cursor"),
        (tick + 0xF8, "v0", 0, "world command"),
        (pc["tick_scene"] + 0x34, "a0", 0, "scene command"),
        (pc["tick_scene"] + 0x54, "v0", 0, "scene command"),
        (mask, "a0", 0, "world mask"),
        (mask, clock, 20, "mask continuity"),
        (pc["tween_opacity"], "a1", 0, "script mask"),
        (mask + 0x80, check.memory(fade + 247, 1), 0, "queued mask alpha"),
        (pc["step_fade"], ctrl, 6, "step_fade input"),
        (pc["step_fade"] + 0x38, clock, 22, "step_fade result"),
        (mask + 0xE0, clock, 20, "tick_fade result"),
        (tick + 0x770, ctrl, 1, "decision flags"),
        (tick + 0x770, clock, 22, "decision clock"),
        (pc["tween_opacity"], "a1", -1, "exit tween"),
        (tick + 0x808, ctrl, 3, "world exit state"),
        (tick + 0x808, "s2", 0, "world exit status"),
        (pc["finish"], "fp:4", 0, "driver status slot"),
        (check.RETURN, "a0", 0, "caller result"),
        (pc["destroy_world"], "a0", 0, "cleanup objects"),
        (check.RESTORE, "v0", 0, "restore saved map state"),
        (check.MAP, "frame", -1, "returned to map"),
    ]


def verify(root, iso_dir):
    counts = Counter()
    with tempfile.TemporaryDirectory() as tmp:
        lib = check.adapter(tmp, "-O2")
        for key in check.z.EDITIONS:
            _, text = check.z.reference(
                SimpleNamespace(iso_dir=iso_dir, elf_dir=None), key
            )
            meta, rows = check.load(root, key, "waiting")

            def replay(events):
                return check.check_rows(key, "waiting", events, meta, text, lib)

            baseline = replay(rows)
            for pc, name, offset, label in mutations(key):
                indexes = (
                    range(len(rows) - 1, -1, -1) if offset < 0 else range(len(rows))
                )
                i = next(
                    index for index in indexes if check.field(rows[index], "pc") == pc
                )
                old = rows[i]
                if name == "frame":
                    changed = dict(old, frame=old[name] + 1)
                elif name in old:
                    changed = dict(old, **{name: hex(check.field(old, name) ^ 1)})
                else:
                    mem = bytearray.fromhex(old["mem"][name])
                    mem[offset] ^= 1
                    changed = dict(old, mem={**old["mem"], name: mem.hex()})
                try:
                    replay([*rows[:i], changed, *rows[i + 1 :]])
                except ValueError as err:
                    if label not in str(err):
                        raise
                    counts[key] += 1
                else:
                    raise AssertionError(f"{key} missed {pc:#x} {name} {label}")
            check.eq(replay(rows), baseline, "unmodified replay")
    print(dict(counts), "trace changes rejected at the expected checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--iso-dir", type=Path, default=check.ISO)
    args = parser.parse_args()
    verify(args.root, args.iso_dir)
