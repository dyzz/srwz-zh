"""Repeat one SP attack with three formations, then use a TRI weapon."""

import argparse
from pathlib import Path

from seed_setup import (
    JP,
    SP_CARD,
    Armsx2Session,
    boot,
    stage,
    addresses,
    require_stage,
    read_trace,
    eq,
)

FORMATIONS = ("tri", "center", "wide")


def make(vm, folder, seed):
    pc = addresses("sp")
    vm.cmd("load " + str(seed.resolve()))
    require_stage(vm, "sp", pc)
    vm.run(3)

    # Dismiss victory conditions. Select the starting squad, then Move.
    def tap(key, n):
        stage.tap(vm, key, n)

    for n in (120, 30, 30):
        tap("circle", n)
    for _ in range(5):
        tap("up", 14)
    for n in (140, 35, 24, 75):
        tap("circle", n)
    tap("up", 14)
    tap("circle", 64)
    tap("left", 14)
    tap("circle", 65)
    vm.cmd("state formation")
    for name in ("begin_battle_setup", "start_battle", "battle_tick"):
        vm.cmd(f"trace {pc[name]:x} name={name}")

    def save(name):
        require_stage(vm, "sp", pc)
        vm.cmd("state " + name)
        start = vm.frame
        tap("circle", 97)
        rows = read_trace(vm, folder / (name + ".jsonl"))
        eq(
            [r["name"] for r in rows[:3]],
            ["begin_battle_setup", "start_battle", "battle_tick"],
            name,
        )
        print(name, [r["frame"] - start for r in rows[:3]], flush=True)

    for name, button in zip(FORMATIONS, (None, "down", "up")):
        if button:
            vm.cmd("load " + str(folder / "formation.p2s"))
            tap(button, 15)
        tap("circle", 120 if button else 110)
        save(name)
    # Choose the second member as leader in the formation menu. Its
    # post-movement TRI weapon avoids the ordinary formation prompt.
    vm.cmd("load " + str(seed.resolve()))
    vm.run(3)
    tap("circle", 120)
    tap("circle", 30)
    for _ in range(3):
        tap("down", 10)
    tap("circle", 38)
    tap("circle", 18)
    tap("down", 14)
    tap("down", 18)
    tap("circle", 40)
    tap("circle", 30)
    tap("circle", 30)
    for _ in range(5):
        tap("up", 14)
    tap("circle", 155)
    tap("circle", 40)
    tap("up", 15)
    for _ in range(3):
        tap("down", 14)
    tap("circle", 40)
    tap("up", 14)
    tap("left", 14)
    tap("circle", 120)
    save("triple")


def run(out, seed):
    folder = out.resolve()
    folder.mkdir(parents=True)
    with Armsx2Session(JP, SP_CARD, folder, renderer="sw", command_timeout=180) as vm:
        if seed is None:
            boot(vm)
            seed = folder / "start.p2s"
        else:
            vm.run(180)
        make(vm, folder, seed)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument(
        "--seed", type=Path, help="SP stage 18 immediately after seed_setup.boot"
    )
    args = p.parse_args()
    run(args.out, args.seed)
