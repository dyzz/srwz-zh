"""Make SP map reaction fixtures by pad input. Uses the unmodified story route."""

import argparse
from pathlib import Path

from capture_setup import (
    JP,
    SP_CARD,
    Armsx2Session,
    addresses,
    eq,
    field,
    read_trace,
    require_stage,
)
import armsx2_stage as stage


def boot(vm):
    stage.boot(vm, "sp")

    # The fourth campaign begins at STAGE index 18 already. Do not redirect
    # the selector or edit any state in EE RAM.
    def tap(key, n):
        stage.tap(vm, key, n)

    tap("circle", 150)
    for _ in range(4):
        tap("down", 20)
    tap("circle", 120)
    tap("circle", 150)
    tap("right", 16)
    tap("circle", 490)
    tap("up", 16)
    tap("circle", 110)
    tap("circle", 620)
    require_stage(vm, "sp", addresses("sp"))
    stage.battle(vm, "sp", 18)
    vm.cmd("state start")


def make(vm, folder):
    pc = addresses("sp")
    for name in (
        "begin_battle_setup",
        "select_animation_mode",
        "start_battle",
        "close_animation",
    ):
        vm.cmd(f"trace {pc[name]:x} name={name}")

    def tap(key, n):
        stage.tap(vm, key, n)

    def save(name):
        require_stage(vm, "sp", pc)
        vm.cmd("state " + name)
        print(name, vm.frame, flush=True)

    def resume(name):
        vm.cmd("load " + str(folder / (name + ".p2s")))
        require_stage(vm, "sp", pc)

    def advance(name, delay, wait, *, new=True):
        if new:
            save(name)
        tap("circle", 100)
        tap("cross", delay)
        tap("circle", wait)
        events = read_trace(vm, folder / (name + ".jsonl"))
        eq(
            [r["name"] for r in events],
            [
                "begin_battle_setup",
                "select_animation_mode",
                "start_battle",
                "close_animation",
            ],
            name,
        )
        eq(field(events[1], "a1"), 1, "map mode")

    resume("start")
    tap("circle", 120)
    tap("circle", 30)
    tap("cross", 21)
    tap("down", 18)
    tap("circle", 25)
    tap("circle", 26)
    tap("circle", 1750)
    stage.skip(vm, 1200)
    stage.skip(vm, 1200)
    advance("counter", 400, 400)
    advance("split", 440, 470)
    save("evasion")
    for name, button in [("defend", "down"), ("evade", "up")]:
        resume("evasion")
        tap("left", 10)
        tap("left", 12)
        tap("circle", 33)
        tap("circle", 25)
        tap(button, 12)
        tap("circle", 85)
        save(name)
    resume("evasion")
    advance("evasion", 421, 720, new=False)
    advance("glomar", 445, 875)
    advance("baldios", 455, 745)
    advance("rocket", 450, 680)
    save("cover")
    tap("left", 14)
    tap("left", 14)
    tap("circle", 40)
    tap("circle", 45)
    tap("up", 16)
    tap("circle", 82)
    save("guard")


def run(folder):
    folder = folder.resolve()
    folder.mkdir(parents=True)
    with Armsx2Session(JP, SP_CARD, folder, renderer="sw", command_timeout=180) as vm:
        boot(vm)
        make(vm, folder)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    run(p.parse_args().out)
