"""Differential checks against local EE captures, without embedding game data."""

import csv
import ctypes as ct
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

from replay import CASES, ROOT, F
from twptrace import sequences


def verify(lib, folder):
    meta = json.loads((folder / "run.json").read_text())
    raw = (F / "raw" / f"TWP{meta['n']:04}").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == meta["sha256"]
    seq = sequences(raw)
    n = meta["n"]
    u, s, p = meta["unit"], meta["slot"], meta["pilot"]
    mem = zipfile.ZipFile(folder / "pre.p2s").read("eeMemory.bin")
    ee = (ct.c_void_p * 3)(ct.cast(ct.c_char_p(mem), ct.c_void_p), None, None)
    # Controlled stubs only for the availability subqueries. No writes to saved EE memory.
    queries = []

    @ct.CFUNCTYPE(ct.c_uint32, *([ct.c_uint32] * 7))
    def available(pc, *args):
        queries.append(pc)
        return 1

    ee[1] = ct.cast(available, ct.c_void_p)
    if n in CASES:
        assert (u, s, p) == CASES[n]
    assert struct.unpack_from("<II", mem, 0xFB9008) == (u, p) and mem[0xFB9044] == s
    assert lib.weapon_record(ee, u, s) == 0x79AA00 + 40 * meta["record"]
    slots = (ct.c_int16 * 21)()
    assert s in slots[: lib.weapon_slots(ee, u, slots)]
    if n == 878:
        ptr = lib.combo_entry(ee, u, s, 0)
        assert struct.unpack_from("<8h", mem, ptr) == (512, 8, 1, 421, 544, 5, 0, 442)
    for i in range(51):
        label = lib.opcode_label(i)
        assert label == struct.unpack_from("<I", mem, 0x4B4330 + 4 * i)[0]
        if i != 4:
            assert (0xC000000 | lib.opcode_target(i) >> 2) == struct.unpack_from(
                "<I", mem, label
            )[0]
    states = []
    hits = []
    ops = Counter()
    clock = Counter()
    menus = []
    validations = 0
    returns = []
    ticks = []
    edges = {}
    op = None
    cur = None
    with (folder / "trace.jsonl").open() as trace:
        for row in map(json.loads, trace):
            pc = int(row["pc"], 16)
            v = int(row["v0"], 16)
            t = row["frame"] - meta["start"]
            if pc == 0x141FE4:
                x = int(row["s0"], 16)
                if not states or states[-1][0] != x:
                    states.append((x, t))
            elif pc == 0x4342F0:
                stack = bytes.fromhex(row["mem"]["sp:144"])
                assert 0 < v <= 28
                if not validations:
                    assert int(row["s0"], 16) == s
                    ids = (ct.c_int16 * 24)()
                    reasons = (ct.c_int8 * 24)()
                    count = lib.viewer_list(ee, u, 1, 0, ids, reasons, 1)
                    if n in CASES:
                        assert (
                            count == v and bytes(ids)[: 2 * v] == stack[80 : 80 + 2 * v]
                        ), (n, ids[:count], struct.unpack_from(f"<{v}h", stack, 80))
                    assert set(queries) <= {0x433310, 0x432BB0}
                    if n in CASES:
                        assert bytes(reasons)[:v] == stack[48 : 48 + v], (
                            n,
                            reasons[:v],
                            list(stack[48 : 48 + v]),
                        )

                assert lib.slot_allowed(int(row["s0"], 16), v, stack[80:], stack[48:])
                validations += 1
            elif pc == 0x42F9B4:
                assert v == 0
            elif pc == 0x432048:
                menu = int(row["s0"], 16)
                assert v == struct.unpack_from("<I", mem, 0x4A0970 + 4 * menu)[0]
                menus.append((t, menu))
            elif pc in (0x143B30, 0x143BA8, 0x4321C0, 0x143D54):
                edges[pc] = t
            elif pc == 0x30E88C:
                assert op is None
                op = v
            elif pc == 0x30E8A8:
                assert op is not None and v == lib.opcode_label(op)
                ops[op] += 1
                op = None
            elif pc == 0x30EFC8:
                ticks.append((t, v))
            elif pc == 0x2E9C50:
                returns.append((t, v))
            elif pc == 0x2FF5B0 and v in seq:
                hits.append((t, seq[v]))
            elif pc == 0x2F3C90:
                assert cur is None
                cur = ct.create_string_buffer(bytes.fromhex(row["mem"]["a0:28"]), 28)
                dt = int(row["a1"], 16) & 255
                duration = None
                repeat = lo = hi = 0
            elif pc == 0x2F3CA8:
                duration = int.from_bytes(
                    bytes.fromhex(row["mem"]["v0:4"])[2:], "little"
                )
            elif pc == 0x2F3CC4:
                repeat = bytes.fromhex(row["mem"]["v0:2"])[1]
            elif pc == 0x2F3D2C:
                a = bytes.fromhex(row["mem"]["a2:5"])
                lo, hi = a[0], a[4]
            elif pc == 0x2F3D58:
                assert (
                    duration is not None
                    and lib.advance(cur, dt, duration, repeat, lo, hi) == v
                )
                assert cur.raw == bytes.fromhex(row["mem"]["a0:28"]), (
                    t,
                    cur.raw,
                    row["mem"],
                )
                clock[v] += 1
                cur = None
    assert op is None and cur is None and validations and hits and ticks == returns
    assert len(ticks) == sum(ops.values()) and not any(v for _, v in ticks[:-1])
    assert ticks[-1] == (edges[0x143BA8], 1)
    assert [x for x, t in states] in (
        [73, 52, 56, 57, 58, 93, 54, 55, 73],
        [73, 52, 53, 56, 57, 58, 93, 54, 55, 73],
    )
    assert menus[-1] == (states[-1][1], 0) and (2, 1) in menus
    assert (
        edges[0x4321C0]
        < edges[0x143B30]
        < ticks[0][0]
        <= hits[0][0]
        <= hits[-1][0]
        < ticks[-1][0]
        < menus[-1][0]
    )
    if n == 471:
        assert clock and set(clock) == {0, 1, 2}
    print(n, states, clock, flush=True)
    return [
        n,
        u,
        s,
        p,
        meta["record"],
        edges[0x4321C0],
        edges[0x143B30],
        ticks[0][0],
        meta["matched"],
        hits[0][0],
        hits[-1][0],
        len(hits),
        ticks[-1][0],
        menus[-1][0],
        len(ticks),
        sum(clock.values()),
        meta["sha256"],
    ]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("checks require assertions")
    with tempfile.TemporaryDirectory() as tmp:
        so = Path(tmp) / "re1.so"
        subprocess.run(
            [
                "cc",
                "-std=c11",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-fPIC",
                "-shared",
                *(ROOT / "decomp/sp/re1").glob("*.c"),
                "-o",
                so,
            ],
            check=True,
        )
        lib = ct.CDLL(str(so))
        if len(sys.argv) < 2:
            raise SystemExit("pass one or more run directories")
        rows = [verify(lib, Path(x)) for x in sys.argv[1:]]
        with open("results.csv", "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(
                "twp unit slot pilot record launch init firstTick sampledResident firstSequence lastSequence sequenceCalls completed viewer dispatchChecks clockChecks sha256".split()
            )
            w.writerows(rows)
