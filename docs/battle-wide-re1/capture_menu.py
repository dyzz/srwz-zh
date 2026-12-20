"""Capture SP normal-viewer inputs, dispatch, stack, and transitions on ARMSX2."""

import argparse
import csv
import gzip
import hashlib
import json
import struct
from pathlib import Path

from replay import Armsx2Session, ROOT
from srwz.iso9660 import member_map, scan_iso9660

JP = (
    ROOT.parent
    / "srwz-zh/build/iso/sources/Super Robot Taisen Z - Special Disc [J].iso"
)
V4 = ROOT / "build/iso/test/battle-wide-v4-sp.iso"
CARD = ROOT.parent / "work/sp-bgm-fixed/attacks-card/save/Mcd001.ps2"
DISCS = {
    "jp": (JP, "9c345c4a19e7abd791b00af707fe1f44086da6b1b21b8a4344a5872b307c5101"),
    "v4": (V4, "630d5a705bd904c3ab40bec6c83c060c0cef3c927db02ff560f3fa41f97828b5"),
}
# No confirmation inside save/load dialogs. Each path starts from the same state.
ROUTES = {
    "items": "xoxx",
    "save_cancel": "xdowxwwx",
    "load_cancel": "xddowxwwx",
    "audio_options": "xdddowxwwx",
    "music": "dddddowxw",
    "partner": "uowx",
    "unit_back": "ooowxx",
    "pilot_back": "dowx",
    "weapon_back": "ddowx",
    "weapon_set": "ddodow",
    "history": "ddodowawbw",
    "clear_first": "rruuyw",
    "clear_second": "rryawbw",
    "clear_support": "rrddyw",
    "clear_defender": "rrrruuyw",
    "tri_first": "ddzuurruuyw",
    "tri_second": "ddzuurryw",
    "clear_guard": "lzzzzzzzzzzzzllowzxwyw",
    "support_pilot": "rrddowdowxwx",
    "support_weapon": "rrddowddowxx",
    "support_mode": "rrddowdddowxx",
    "support_pair": "rrddowuowxx",
    "formation_second": "uurrwodow",
    "formation_third": "uurrwouow",
    "wing_shortcuts": "rrzuzdzdzuuuzuzuzw",
    "tri_start": "ddzwt",
    "reject_21": "ddzzzzt",
    "reject_23": "ddzzzzzt",
    # Follow each distinct removal through validation and a complete battle.
    "clear_first_play": "rruuywt",
    "clear_second_play": "rrywt",
    "clear_defender_play": "rrrruuywt",
    "clear_support_play": "rrddywt",
    "clear_guard_play": "lzzzzzzzzzzzzllowzxwywt",
    "tri_first_play": "ddzuurruuywt",
    "clear_start": "ddzuurrywt",
    "partner_set": "uowuow",
    "view_left": "llw",
    "view_right": "rrw",
    "swap_units": "odowxxw",
    "swap_pilots": "dodow",
    "pilot_set": "doow",
    "toggles": "qhjw",
    "wing_toggle": "rrssddsw",
    "guard_toggle": "rrrrdsw",
    "quick_unit": "zw",
    "quick_pilot": "dzw",
    "quick_mode": "dddzw",
    "quick_formation": "uurrwzw",
    "quick_team": "ddddzw",
    "quick_music": "dddddzw",
    "team_set": "ddddowdow",
    "music_set": "dddddowdow",
    "formation_set": "uurrwoow",
    "support_unit": "rrddowoxwxw",
    "support_quick": "rrddowzwxw",
    "mode": "dddowx",
    "formation": "uurrwowx",
    "support": "rrddowx",
    "support2": "rrdddowx",
    "team": "ddddowx",
    # Cycle to unit 178. Its auxiliary pilot row is absent for the starting units.
    "copilot_leader": "z" * 43 + "dzdduzowxw",
    "copilot_first": "rruuuu" + "z" * 42 + "dzzdzowxw",
    "copilot_second": "rru" + "z" * 42 + "dzzdzowxw",
    "copilot_support": "rrddow" + "z" * 43 + "ddowxxw",
    "pilot_then_weapon": "ouowdowxxw",
    "wing_pages": "rruuuusowxdowxdowxdowxdowxdowxddsw",
    "tri_toggles": "ddzjhw",
    "guard_pair": "rrrrddsw",
    "guard_single": "lzzzzzzzzzzzzllowzxwsw",
    "change_side": "uuow",
    "music_left": "xdddodoroxxwdddddo",
    "cursor_launch": "ddddddo",
    "exit": "xdddddown",
    "start": "t",
}
REJECTED = {"reject_21": "00020404", "reject_23": "00020404", "reject": "00020101"}
V4_STATES = {
    201: "run201",
    349: "run349",
    471: "verify471",
    479: "run479",
    601: "extra601",
    650: "run650",
    721: "run721",
    878: "run878",
}
KEYS = dict(
    o="circle",
    x="cross",
    u="up",
    d="down",
    l="left",
    r="right",
    t="start",
    a="l3",
    b="r3",
    s="square",
    q="triangle",
    h="l2",
    j="r2",
)
STATE = "@763710:352"
FRAME = "@763870:382"
FLAGS = "@4cb494:17"
SCENE = "@5a2bb8:20"


def confirmation(case, keys):
    """Row 2 (circle) and the Start shortcut share the confirmation handler."""
    if case == "cursor_launch":
        return "circle"
    return "start" if keys.endswith("t") else None


def image(disc):
    iso, sha = DISCS[disc]
    record = member_map(scan_iso9660(iso))["SLPS_259.20"]
    with iso.open("rb") as f:
        f.seek(record.extent_lba * 2048)
        elf = f.read(record.size)
    if hashlib.sha256(elf).hexdigest() != sha:
        raise ValueError(f"unexpected {disc} SLPS_259.20")
    table = struct.unpack_from("<I", elf, 28)[0]
    stride, n = struct.unpack_from("<HH", elf, 42)
    for i in range(n):
        kind, offset, base, _, length = struct.unpack_from(
            "<5I", elf, table + stride * i
        )
        if kind == 1 and base == 0x100000 and length == 0x3CAD80:
            return elf[offset : offset + length]
    raise ValueError("missing EE segment")


def prepare(out):
    """Cold boot Japanese SP with a card copy. No memory writes or preloaded state."""
    out.mkdir(exist_ok=False, parents=True)
    with Armsx2Session(JP, CARD, out, renderer="sw", command_timeout=180) as v:
        v.run(1800)
        for key, delay in [
            ("start", 150),
            ("right", 55),
            ("down", 55),
            ("circle", 150),
            ("circle", 180),
            ("cross", 55),
            ("circle", 132),
        ]:
            v.press(key)
            v.run(delay)
        ensure_viewer(v)
        v.shot("settings")
        v.cmd("state " + str(out / "pre.p2s"))


def word(v, a):
    return int.from_bytes(v.read_ram(a, 4), "little")


def ensure_viewer(v):
    cfg = word(v, 0x7633E8)
    if not (
        word(v, 0x5A2BB8) == 73
        and v.read_ram(0x4CB494, 1) == b"\x01"
        and 0 < cfg < 0x2000000 - 3876
        and v.read_ram(0x763719, 1) == b"\x00"
        and v.read_ram(0x763711, 1) == b"\x00"
    ):
        raise ValueError("not SP normal settings")
    return cfg


DIAG = "@7633e0:4"
REQUEST_FLAG = "@4cb16c:1"
VALIDATE = 0x410260
VALIDATE_SIZE = 4720
SLOTS_LEN = 853 * 21 * 2
MATCHING = ROOT / "decomp/sp/matching"


def validation_calls(segment):
    """Actual caller return addresses, including the v4 music redirect."""
    code = struct.iter_unpack(
        "<I", segment[VALIDATE - 0x100000 : VALIDATE - 0x100000 + VALIDATE_SIZE]
    )
    return {
        VALIDATE + 4 * i + 8: (word & 0x3FFFFFF) << 2
        for i, (word,) in enumerate(code)
        if word >> 26 == 3
    }


def menu_symbols():
    # Don't instrument the animation loops in the earlier RE1-A set.
    with (MATCHING / "layout.tsv").open() as f:
        return {
            int(r["address"], 0): r["symbol"]
            for r in csv.DictReader(f, delimiter="\t")
            if not 0x2E8000 <= int(r["address"], 0) < 0x300000
        }


def arm(v, cfg, targets, segment, case):
    selection = f"@{cfg:x}:158"
    setup = f"@{cfg:x}:1272 {DIAG} {REQUEST_FLAG}"
    probes = {
        0x431C80: f"{STATE} @625000:382 {FLAGS}",
        0x431F84: FRAME,
        0x431FA0: FRAME,
        0x431FD4: "",
        0x431FEC: "",
        0x431FF8: "",
        0x432000: f"{FLAGS} {FRAME}",
        0x432048: f"{STATE} {FRAME} {selection}",
        0x432050: f"{STATE} {selection}",
        0x432070: "",
        0x432080: "",
        0x432058: "",
        0x432014: "",
        0x43201C: "",
        0x432024: "",
        0x431F98: "",
        0x411790: selection,
        0x411804: selection,
        0x411814: "",
        0x411824: "",
        0x432DC0: "",
        0x41183C: "",
        0x411840: selection,
        0x411848: selection,
        0x413378: f"@{cfg:x}:3876",
        0x413380: f"@{cfg:x}:3876",
        0x413478: f"@{cfg:x}:3876",
        0x413480: f"@{cfg:x}:3876",
        0x430DB0: STATE,
        0x430DE0: STATE,
        0x430DF0: f"{STATE} {selection}",
        0x4311E0: STATE,
        0x43112C: f"{STATE} {selection}",
        0x4311D4: f"{STATE} {selection}",
        0x431260: STATE,
        0x413210: f"@{cfg:x}:3876",
        0x413388: f"@{cfg:x}:3876",
        0x4133A0: f"@{cfg:x}:3876",
        0x413488: f"@{cfg:x}:3876",
        VALIDATE: setup,
        0x42F9B4: setup,
        0x413E90: f"a1:12 {DIAG}",
        0x4142B0: f"a2:1 {DIAG}",
        0x432090: f"{STATE} {FLAGS} {SCENE}",
        0x432278: f"{STATE} {FLAGS} {SCENE}",
        0x4320EC: "",
        0x43213C: "",
        0x4321AC: "",
        0x440720: "",
        0x143BA8: "",
        0x432290: "",
        0x143B30: "",
        0x4321C8: SCENE,
        0x432030: "",
        0x417880: "",
        0x42EB64: "",
        0x42FE18: "",
    }
    if case in ("view_left", "view_right"):
        # Follow the focus callback and the old focus flag through the attempted change.
        probes.update(
            {
                0x416E00: "a0:68 @763670:4",
                0x416E34: "",
                0x416E3C: "",
                0x416E54: "a0:4",
                0x416E58: "a0:4",
                0x416EB8: "@763670:4",
                0x4221C0: "",
                0x4221E0: "",
            }
        )
    for ra, callee in validation_calls(segment).items():
        probes[ra] = setup + (" sp:608" if callee == 0x433BE0 else "")
        probes.setdefault(callee, "")
    for pc in (*targets, *menu_symbols()):
        probes.setdefault(pc, "")
    v.cmd("untrace")
    for pc, mem in probes.items():
        v.cmd(f"trace {pc:x} {mem}".strip())


def gather(v, out, case, seed, keys, disc, pristine):
    v.cmd("load " + str(seed))
    cfg = ensure_viewer(v)
    # Check the executable in this specific loaded state. Keep variant differences
    # separate from the original-vs-linked comparison performed by the checker.
    segment = v.read_ram(0x100000, len(pristine))
    targets = struct.unpack("<16I", v.read_ram(0x4A0970, 64))
    slots = v.read_ram(0x791E00, SLOTS_LEN)
    high = max(i for (i,) in struct.iter_unpack("<h", slots))
    if not 0 < high < 32768:
        raise ValueError("empty weapon table")
    with gzip.open(out / (case + ".weapons.gz"), "wb") as f:
        f.write(slots)
        f.write(v.read_ram(0x79AA00, (high + 1) * 40))
    arm(v, cfg, targets, segment, case)
    t0 = v.frame
    meta = dict(
        disc=disc,
        seed=hashlib.sha256(seed.read_bytes()).hexdigest(),
        cfg=hex(cfg),
        frame=t0,
        keys=keys,
        menu=targets,
        inputs=[],
        dropped=0,
    )
    with gzip.open(out / (case + ".ee.gz"), "wb") as f:
        f.write(segment)
    done = False
    returned = False
    with gzip.open(out / (case + ".jsonl.gz"), "wb") as stream:

        def collect():
            nonlocal done, returned
            part = out / "part"
            reply = v.cmd("tracedump " + str(part)).lines[-1]
            if not reply.endswith("(0 dropped)"):
                raise ValueError(reply)
            for line in part.read_bytes().splitlines():
                row = json.loads(line)
                pc = int(row["pc"], 16)
                if pc == 0x143BA8:
                    done = True
                if done and pc == 0x432048 and int(row["s0"], 16) == 0:
                    returned = True
                stream.write(line + b"\n")

        for key in keys:
            if key in ("w", "n"):
                v.run(80 if key == "w" else 160)
            elif key in ("y", "z"):
                # R1 must have been held for at least 9 menu ticks.
                button = "square" if key == "y" else "circle"
                meta["inputs"].append((v.frame - t0, "hold r1"))
                v.cmd("hold r1")
                v.run(13)
                meta["inputs"].append((v.frame - t0, button))
                v.press(button)
                v.cmd("release r1")
                v.run(34)
            else:
                meta["inputs"].append((v.frame - t0, KEYS[key]))
                v.press(KEYS[key])
                v.run(24)
            collect()
        if confirmation(case, keys) and case not in REJECTED:
            for _ in range(60):
                v.run(300)
                collect()
                if returned and v.read_ram(0x4CB4A4, 1) == b"\x00":
                    break
            if not returned:
                raise TimeoutError(case)
            ensure_viewer(v)
        if case in REJECTED:
            v.run(120)
            collect()
            ensure_viewer(v)
    meta["end"] = v.frame
    meta["scene"] = word(v, 0x5A2BB8)
    meta["phase"] = v.read_ram(0x4CB4A4, 1)[0]
    v.shot(case)
    (out / (case + ".json")).write_text(json.dumps(meta, indent=2) + "\n")
    print(case, v.frame - t0, meta["scene"], meta["phase"], flush=True)


def capture(out, disc, seed, only):
    iso, _ = DISCS[disc]
    pristine = image(disc)
    out.mkdir(parents=True, exist_ok=False)
    if disc == "jp":
        cases = {name: (seed, keys) for name, keys in ROUTES.items()}
    else:
        cases = {
            f"twp{n:04}": (seed / run / "pre.p2s", "t") for n, run in V4_STATES.items()
        }
        cases.update(
            reject=(seed / "run601/pre.p2s", "t"),
            unit_undo=(seed / "verify471/pre.p2s", "ooowxx"),
            pilot_undo=(seed / "verify471/pre.p2s", "dooxx"),
        )
    if only:
        cases = {name: cases[name] for name in only}
    with Armsx2Session(iso, CARD, out, renderer="sw", command_timeout=180) as v:
        v.run(170)
        for name, (state, keys) in cases.items():
            gather(v, out, name, state, keys, disc, pristine)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("disc", choices=("jp", "v4"))
    p.add_argument("out", type=Path)
    p.add_argument("--seed", type=Path, help="JP pre.p2s or v4 RE1 run directory")
    p.add_argument("--only", nargs="+")
    args = p.parse_args()
    root = args.out.resolve()
    if args.disc == "jp" and not args.seed:
        image("jp")
        prepare(root / "boot")
        seed = root / "boot/pre.p2s"
    else:
        seed = (args.seed or ROOT / "work/re1").resolve()
    capture(root / args.disc, args.disc, seed, args.only)
