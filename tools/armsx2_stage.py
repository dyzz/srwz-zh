#!/usr/bin/env python3
"""Launch a STAGE archive index in a disposable headless ARMSX2 session."""

import argparse
import json
import struct
import tempfile
from dataclasses import dataclass
from pathlib import Path

if __package__:
    from .srwz.armsx2_runtime import Armsx2Session
    from .srwz.codec import decode_production
    from .srwz.iso9660 import member_map, scan_iso9660
    from .srwz.iso_layout import read_executable_archive_offsets
    from .srwz.stage_formations import STAGE_OFFSET_SPEC
else:
    from srwz.armsx2_runtime import Armsx2Session
    from srwz.codec import decode_production
    from srwz.iso9660 import member_map, scan_iso9660
    from srwz.iso_layout import read_executable_archive_offsets
    from srwz.stage_formations import STAGE_OFFSET_SPEC

ROOT = Path(__file__).resolve().parents[1]
# Slot for next stage, immediately followed by the loaded stage halfword.
EDITIONS = {
    "original": ("SLPS_258.87", 0x558564, 0x7566F0),
    "best": ("SLPS_732.70", 0x558D64, 0x756EF0),
    "sp": ("SLPS_259.20", 0x5DBB24, 0x8045F0),
}
STORY_TABLE = 0x488674
STORY_FIRST = (1, 7, 13, 18, 23)
CHALLENGE_TABLE = 0x48B4F0
CHALLENGES = tuple(range(39, 57))


@dataclass(frozen=True)
class Stage:
    index: int
    filename: str
    header: bytes


def selectable(edition, index):
    if edition == "sp":
        return (1 <= index <= 29 and index not in (6, 10, 12, 17, 22)) or index in CHALLENGES
    return 1 <= index <= 153


def catalog(iso, edition):
    members = member_map(scan_iso9660(iso))
    if EDITIONS[edition][0] not in members:
        raise ValueError(f"ISO does not match {edition}")
    with iso.open("rb") as stream:
        def read(name):
            item = members[name]
            stream.seek(item.extent_lba * 2048)
            return stream.read(item.size)
        hb = read("HEDBDY/HB.BIN")
        data = read("DATA/STAGE.BIN")
    if edition == "sp":
        offsets = struct.unpack_from("<69I", hb, 0x5170)
    else:
        offsets = read_executable_archive_offsets(hb, STAGE_OFFSET_SPEC, len(data))
    if offsets[0] or offsets[-1] != len(data) or any(a >= b for a, b in zip(offsets, offsets[1:])):
        raise ValueError("invalid STAGE directory")
    stages = {}
    for i, (a, b) in enumerate(zip(offsets, offsets[1:])):
        if not selectable(edition, i):
            continue
        raw = decode_production(data[a:b]).output
        name = raw[48:64].split(b"\0")[0].decode("ascii")
        if raw[16:20] != b"MWo3" or not name.startswith("stg_") or len(raw) <= 400:
            raise ValueError(f"unexpected STAGE {i} header")
        stages[i] = Stage(i, name, raw[16:28])
    return stages


def sp_route(index):
    if not selectable("sp", index):
        raise ValueError("not a story or challenge stage")
    if index in CHALLENGES:
        return "challenge", CHALLENGE_TABLE, "<H", 39
    # The fifth campaign can be locked. Use the first story's boot context
    # for that group without changing the player's unlock flags.
    group = 0 if index >= 23 else max(j for j, start in enumerate(STORY_FIRST) if start <= index)
    return group + 1, STORY_TABLE + 4 * group, "<I", STORY_FIRST[group]


def tap(vm, key, frames):
    vm.press(key)
    vm.run(frames)


def redirect(vm, address, fmt, expected, target):
    before = struct.pack(fmt, expected)
    if vm.read_ram(address, len(before)) != before:
        raise RuntimeError(f"unexpected stage selector at {address:#x}, check the card and game screen")
    vm.cmd(f"poke {address:x} " + struct.pack(fmt, target).hex())
    return before


def boot(vm, edition):
    vm.run(1500)
    tap(vm, "start", 240 if edition == "sp" else 100)
    if edition == "sp":
        tap(vm, "circle", 200)
        if vm.read_ram(STORY_TABLE, 20) != struct.pack("<5I", *STORY_FIRST):
            raise RuntimeError("unknown SP story menu table")
        if vm.read_ram(CHALLENGE_TABLE, 36) != struct.pack("<18H", *CHALLENGES):
            raise RuntimeError("unknown SP challenge menu table")
    else:
        # Fixture: the last occupied intermission save, immediately after STAGE 001.
        for button, delay in (("down", 15), ("circle", 150), ("up", 15), ("circle", 680)):
            tap(vm, button, delay)
        if vm.read_ram(EDITIONS[edition][1], 4) != struct.pack("<HH", 2, 1):
            raise RuntimeError("expected the stage 1 clear intermission fixture")
    vm.cmd("state selector")


def launch(vm, edition, stage):
    _, slot, base = EDITIONS[edition]
    index = stage.index
    if edition == "sp":
        route, addr, fmt, first = sp_route(index)
        if route == "challenge":
            tap(vm, "down", 24)
            tap(vm, "circle", 180)
            tap(vm, "circle", 160)
        else:
            tap(vm, "circle", 150)
            for _ in range(route):
                tap(vm, "down", 20)
            tap(vm, "circle", 120)
            tap(vm, "circle", 150)
            tap(vm, "right", 16)  # decline linked bonuses
        old = redirect(vm, addr, fmt, first, index)
        try:
            tap(vm, "circle", 490)
            if route in (3, 4):
                tap(vm, "up", 16)
                tap(vm, "circle", 110)
                tap(vm, "circle", 620)
        finally:
            vm.cmd(f"poke {addr:x} " + old.hex())
    else:
        route = "intermission"
        redirect(vm, slot, "<H", 2, index)
        for _ in range(6):
            tap(vm, "down", 12)
        tap(vm, "circle", 520)
        tap(vm, "circle", 180)
    for _ in range(60):
        ids = struct.unpack("<HH", vm.read_ram(slot, 4))
        header = vm.read_ram(base + 16, 12)
        name = vm.read_ram(base + 48, 16).split(b"\0")[0]
        if ids == (index, index) and header == stage.header and name == stage.filename.encode():
            return route
        vm.run(15)
    raise RuntimeError(f"STAGE {index} did not load: slots={ids}, resource={name!r}")


def fast_forward(vm, frames):
    vm.cmd("hold r1")
    vm.cmd("hold circle")
    vm.run(frames)
    vm.cmd("release circle")
    vm.cmd("release r1")
    vm.run(40)


def skip(vm, frames):
    vm.cmd("hold r1")
    vm.press("start")
    vm.cmd("release r1")
    vm.run(frames)


def battle(vm, edition, index):
    # Fixed inputs for the test fixtures. Keep the opening state for recovery.
    if edition != "sp":
        skip(vm, 1100)
        skip(vm, 800)
        fast_forward(vm, 3700)
    elif index == 18:
        tap(vm, "circle", 70)
        fast_forward(vm, 5200)
        tap(vm, "circle", 50)
        fast_forward(vm, 5000)
        tap(vm, "circle", 40)
        fast_forward(vm, 1550)
    else:
        skip(vm, 600)
        tap(vm, "circle", 70)
        fast_forward(vm, 900)
        skip(vm, 850)
        fast_forward(vm, 3700)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", choices=EDITIONS)
    parser.add_argument("indices", type=int, nargs="*", help="STAGE.BIN indices, not episode numbers")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--iso", type=Path)
    parser.add_argument("--card", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--metal", action="store_true", help="Metal 4x instead of software")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--battle", action="store_true", help="replay battlefield inputs for SP 018/021 or main 040")
    mode.add_argument("--advance", type=int, default=0, help="hold R1 and circle for N frames after entry")
    args = parser.parse_args()
    edition = args.edition
    iso = args.iso or ROOT / f"build/iso/test/native-gallery-final/multilang-{edition}-wide.iso"
    stages = catalog(iso, edition)
    if args.list:
        for i, stage in stages.items():
            print(f"{i:03}  {stage.filename}")
        return
    if not args.indices or args.advance < 0 or len(set(args.indices)) != len(args.indices):
        parser.error("specify distinct STAGE indices and a nonnegative advance")
    for i in args.indices:
        if args.battle and i not in ((18, 21) if edition == "sp" else (40,)):
            parser.error("battle inputs only available for SP 018/021 or main 040")
        if i not in stages:
            parser.error(f"unsupported STAGE {i}, see --list")
    default_card = (ROOT.parent / "work/wide-fix-20261125/qa2-sp/game/save/Mcd001.ps2" if edition == "sp"
                    else ROOT / f"work/analysis/three-source-build-verification-20261119/{edition}/saved/save/Mcd001.ps2")
    card = args.card or default_card
    if not card.is_file():
        parser.error(f"missing test card {card}, provide --card")
    if args.out:
        out = args.out
        out.mkdir(parents=True, exist_ok=False)
    else:
        parent = ROOT / "work/analysis/stage-launch"
        parent.mkdir(parents=True, exist_ok=True)
        out = Path(tempfile.mkdtemp(prefix=f"{edition}-{args.indices[0]:03}-", dir=parent))
    with Armsx2Session(iso, card, out, renderer="metal" if args.metal else "sw",
                       upscale=4 if args.metal else 1) as vm:
        boot(vm, edition)
        for n, i in enumerate(args.indices):
            if n:
                vm.cmd("load selector")
            label = f"stage-{i:03}"
            try:
                route = launch(vm, edition, stages[i])
            except RuntimeError:
                vm.shot(label + "-failed")
                raise
            vm.shot(label)
            vm.cmd("state " + label)
            proof = dict(iso=str(iso.resolve()), edition=edition, stage=i, filename=stages[i].filename,
                         entry=route, frame=vm.frame, verified="stage slots and loaded resource")
            (out / (label + ".json")).write_text(json.dumps(proof, indent=2) + "\n")
            print(label, stages[i].filename, out / (label + ".p2s"), flush=True)
            if args.advance or args.battle:
                if args.battle:
                    battle(vm, edition, i)
                else:
                    fast_forward(vm, args.advance)
                vm.shot(label + "-later")
                vm.cmd("state " + label + "-later")


if __name__ == "__main__":
    main()
