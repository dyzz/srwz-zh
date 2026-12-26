"""Reject altered event and memory copies of each real battle preparation."""

import argparse
import copy
import gzip
import json
from pathlib import Path

import check_map_setup as cm


def flip(hex_data, i):
    data = bytearray.fromhex(hex_data)
    data[i] ^= 1
    return data.hex()


def rejects(fn, why):
    try:
        fn()
    except ValueError as error:
        if why not in str(error):
            raise
    else:
        raise AssertionError("did not reject " + why)


def verify(root):
    for key in cm.CASES:
        case = "guard" if key == "sp" else "counter"
        folder = root / key / case
        meta = json.loads((folder / "meta.json").read_text())
        src = [
            json.loads(line)
            for line in gzip.decompress(
                (folder / "trace.jsonl.gz").read_bytes()
            ).splitlines()
        ]
        pc = cm.addresses(key)

        def replay(events):
            return cm.result_for(key, case, meta, events)[1]

        plan = replay(src)
        cm.setup_replay.execute([plan])
        events = copy.deepcopy(src)
        events[0]["ra"] = "0x00000000"
        rejects(lambda: replay(events), "unexpected call")
        events = copy.deepcopy(src)
        events[1]["cycle"] = events[0]["cycle"]
        rejects(lambda: replay(events), "out-of-order")
        events = copy.deepcopy(src)
        e = next(e for e in events if e["name"] == "after_redirect_squad")
        events.remove(e)
        rejects(lambda: replay(events), "external return")
        events = copy.deepcopy(src)
        last = cm.memory(*cm.ctx_ranges(key, pc)[-1])
        e = cm.once(events, "open_animation")
        e["mem"][last] = flip(e["mem"][last], -1)
        rejects(lambda: replay(events), "context before open")
        events = copy.deepcopy(src)
        cm.once(events, "select_animation_mode")["a1"] = "0x00000004"
        rejects(lambda: replay(events), "stage playback mode")
        events = copy.deepcopy(src)
        e = cm.once(events, "configure_playback")
        work = cm.memory(pc["action_work"], 204)
        e["mem"][work] = flip(e["mem"][work], 0)
        rejects(lambda: replay(events), "packed work")

        def fails(p, why):
            rejects(
                lambda: cm.setup_replay.execute([p]),
                "Error: " + plan["name"] + " " + why,
            )

        for phase, expected in [
            ("initialized", "init_battle_info"),
            ("finished", "prepare_animation"),
        ]:
            for j in range(len(plan[phase])):
                p = copy.deepcopy(plan)
                block = p[phase][j]
                block[1] = flip(block[1], -1)
                fails(p, expected + " at " + hex(block[0] + len(block[1]) // 2 - 1))
        p = copy.deepcopy(plan)
        p["calls"][0]["args"][0] ^= 4
        fails(p, "argument redirect_squad")
        p = copy.deepcopy(plan)
        p["calls"][0], p["calls"][1] = p["calls"][1], p["calls"][0]
        fails(p, "service #1")
        p = copy.deepcopy(plan)
        next(c for c in p["calls"] if c["name"] == "pilot_portrait")["result"] ^= 1
        fails(p, "prepare_animation")
        # Change a live model's HP at the start. Check for a change in output,
        # without ever writing to a savestate or the emulator.
        p = copy.deepcopy(plan)
        addr = cm.field(next(e for e in src if e["name"] == "add_member"), "a1") + 216
        block = next(b for b in p["input"] if b[0] <= addr < b[0] + len(b[1]) // 2)
        block[1] = flip(block[1], addr - block[0])
        fails(p, "prepare_animation")
        print(key, case, "6 trace and 9 C replay mutations rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    verify(parser.parse_args().root)
