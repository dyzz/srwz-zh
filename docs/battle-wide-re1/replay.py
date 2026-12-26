"""Capture SP viewer transitions and EE calls. No code patch, no forced acceptance."""

import argparse
import csv
import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from srwz.armsx2_runtime import Armsx2Session  # noqa: E402

G = ROOT / "work/analysis/sp-gallery-bg-20261217"
F = G / "fx"
# TWP -> unit variant, zero-based slot, pilot
CASES = {
    201: (66, 6, 121),
    349: (7, 7, 14),
    471: (641, 1, 577),
    479: (647, 1, 577),
    650: (823, 2, 753),
    721: (163, 3, 108),
    878: (512, 8, 421),
}
BASE = 0x1597AC0


def choose(n, pilot=None):
    with Path(__file__).with_name("selection.csv").open() as fp:
        row = next((r for r in csv.DictReader(fp) if int(r["TWP"]) == n), None)
    if not row or row["filter"] != "listed":
        raise ValueError("no native viewer slot")
    u, s = int(row["firstListedUnit"]), int(row["slot"])
    if pilot is None:
        if row["comboPilot"] and int(row["comboPilot"]) >= 0:
            pilot = int(row["comboPilot"])
        elif n in CASES:
            pilot = CASES[n][2]
    if pilot is None:
        raise ValueError(f"provide --pilot for unit {u}")
    return u, s, pilot


def run(n, out, menu, limit, pilot=None):
    u, s, p = choose(n, pilot)
    raw = (F / "raw" / f"TWP{n:04}").read_bytes()
    if (
        struct.unpack_from("<H", (F / "siwp.bin").read_bytes(), 8 * (21 * u + s))[0]
        != n
    ):
        raise ValueError("siWp mismatch")
    out.mkdir(parents=True, exist_ok=False)
    iso = ROOT / "build/iso/test/battle-wide-v4-sp.iso"
    card = ROOT.parent / "work/sp-bgm-fixed/attacks-card/save/Mcd001.ps2"
    with Armsx2Session(iso, card, out, command_timeout=180) as v:
        v.run(170)
        v.cmd("load " + str(menu))
        if menu.name == "menu.p2s":
            v.press("circle")
            v.run(132)

        def word(addr):
            return int.from_bytes(v.read_ram(addr, 4), "little")

        if (
            word(0x5A2BB8),
            word(0x7633E8),
            v.read_ram(0x763719, 2),
            v.read_ram(0x4CB494, 1),
        ) != (73, 0xFB9000, b"\0\0", bytes([1])):
            raise ValueError("expected SP normal settings")
        rec = int.from_bytes(v.read_ram(0x791E00 + 42 * u + 2 * s, 2), "little")
        if not rec:
            raise ValueError("empty weapon slot")
        for a in (0xFB9000, 0xFB90A0):
            for off, b in [(8, struct.pack("<II", u, p)), (68, bytes([s]))]:
                v.cmd(f"poke {a + off:x} {b.hex()}")
                if v.read_ram(a + off, len(b)) != b:
                    raise ValueError("readback")
        v.run(26)
        v.cmd("state " + str(out / "pre.p2s"))
        probes = [
            "42f9b4",
            "432048",
            "143b30",
            "143ba8",
            "143d54",
            "4321c0",
            "2e9efc",
            "2e9c50",
            "30e88c",
            "30e8a8",
            "30efc8",
            "2ff5b0",
            "4342f0 sp:144",
            "141fe4",
        ]
        if n == 471:
            probes += [
                "2f3c90 a0:28",
                "2f3ca8 v0:4",
                "2f3cc4 v0:2",
                "2f3d2c a2:5",
                "2f3d58 a0:28",
            ]
        for pc in probes:
            v.cmd("trace " + pc)
        start = v.frame
        v.press("start")
        matched = None
        entered = False
        finished = False
        with (out / "trace.jsonl").open("wb") as stream:
            for t in range(30, limit + 1, 30):
                v.run(start + t - v.frame)
                if (
                    not matched
                    and v.read_ram(BASE + 96, 320) == raw[96:416]
                    and v.read_ram(BASE, len(raw)) == raw
                ):
                    matched = t
                    v.shot("resident")
                if matched and t == matched + 420:
                    v.shot("sample")
                if t % 300:
                    continue
                path = out / "part"
                v.cmd("tracedump " + str(path))
                for line in path.read_bytes().splitlines():
                    stream.write(line + b"\n")
                    r = json.loads(line)
                    pc = int(r["pc"], 16)
                    if pc == 0x42F9B4 and int(r["v0"], 16):
                        raise ValueError("menu rejection")
                    if pc == 0x143B30:
                        entered = True
                    if pc == 0x143BA8 and entered:
                        finished = True
                    if pc == 0x432048 and finished and int(r["s0"], 16) == 0:
                        break
                else:
                    continue
                break
            else:
                raise TimeoutError("missing return to viewer")
        path.unlink()
        v.shot("returned")
        if not matched or word(0x5A2BB8) != 73:
            raise ValueError("incomplete")
        result = dict(
            n=n,
            unit=u,
            slot=s,
            pilot=p,
            record=rec,
            start=start,
            matched=matched,
            sha256=hashlib.sha256(raw).hexdigest(),
        )
        (out / "run.json").write_text(json.dumps(result))
        print(result)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("twp", type=int)
    a.add_argument("out", type=Path)
    a.add_argument("--pilot", type=int, help="override with known compatible pilot ID")
    a.add_argument("--menu", type=Path, default=G / "boot/menu.p2s")
    a.add_argument("--limit", type=int, default=18000)
    args = a.parse_args()
    run(
        args.twp,
        args.out.resolve(),
        args.menu.resolve(strict=True),
        args.limit,
        args.pilot,
    )
