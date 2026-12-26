"""Replay the eight animation helpers using observations from ARMSX2, without frames."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import struct
import tempfile

from capture_helpers import (
    CACHE,
    CONTROL,
    PORT,
    DECODER,
    HIT,
    N,
    POOLS,
    RENDERER,
    specs,
    pool_chunks,
)
from check_world import eq, field, mem, image, joined_ranges, records, write
from check_menu import code_check
from test_helpers import Helpers


def word(raw, i):
    return struct.unpack_from("<I", raw, i)[0]


def half(raw, i=0):
    return struct.unpack_from("<h", raw, i)[0]


def regs(r, *names):
    return tuple(field(r, k) for k in names)


def feedback(r):
    a, b = map(lambda k: mem(r, k), HIT.split())
    return b + b"".join(a[i : i + 2] for i in range(0, 17, 4))


def cstr(b):
    if b"\0" not in b:
        raise ValueError("unterminated resource path")
    return b.split(b"\0", 1)[0]


class Replay:
    def __init__(self, engines, meta, events):
        self.e = engines
        self.h = sha256()
        self.case = meta["case"]
        self.meta = meta
        self.visits = Counter()
        self.events = iter(events)
        self.next = None
        self.index = 0
        self.state = None
        self.stack = None
        self.seen = []
        self.keys = []
        self.actions, self.orders, self.hits = {}, {}, {}
        self.feedback_at = None
        self.fetch()

    def fetch(self):
        self.next = next(self.events, None)
        self.pc = None if self.next is None else field(self.next, "pc")
        self.index += 1

    def take(self, pc):
        eq(self.pc, pc, f"{self.case} event {self.index}, expected {pc:#x}")
        row = self.next
        self.fetch()
        self.visits[hex(pc)] += 1
        return row

    def compare(self, actual, expected, label):
        eq(actual, expected, label)
        self.h.update(
            actual if isinstance(actual, bytes) else repr(actual).encode() + b"\n"
        )

    def files(self):
        entry = self.pc
        r = self.take(entry)
        raw = cstr(mem(r, "a0:48"))
        if entry == 0x30F180:
            flag = -1
            path = cstr(mem(self.take(0x30F19C), "sp:80")[16:])
            result = self.take(0x30F1A4)
        else:
            flag = field(r, "a1")
            req = self.take(0x30F1D8)
            eq(field(req, "a1"), flag, "index flag")
            path = cstr(mem(req, "sp:96")[32:])
            result = self.take(0x30F1E0)
        for e in self.e:
            self.compare(path, e.path(raw, flag), "resolved file name")
        self.seen.append((raw.decode("ascii"), flag, field(result, "v0")))
        self.visits["files"] += 1

    def pool(self):
        r = self.take(0x2E89C0)
        pc = field(r, "ra")
        stride, h, t, p = POOLS[pc]
        header, tags, store = RENDERER + h, RENDERER + t, RENDERER + p
        self.compare(
            regs(r, "a0", "a1", "a2", "a3", "t0"),
            (header, tags, N, stride, store),
            "pool arguments",
        )
        after = self.take(pc)
        head, *parts = [mem(after, k) for k in pool_chunks(h, t)]
        expected = bytearray(mem(r, "a0:32"))
        struct.pack_into("<II", expected, 4, 0, tags)
        struct.pack_into("<IIII", expected, 16, tags + 12 * (N - 1), 0, tags, N)
        self.compare(head, bytes(expected), "free list sentinels")
        for e in self.e:
            self.compare(
                b"".join(parts),
                e.pool(header, tags, store, N, stride),
                "free list links",
            )
        self.visits["pool" + str(stride)] += 1

    def icon(self, id_):
        r = self.take(0x174C10)
        self.compare(
            regs(r, "ra", "a0", "a1"), (0x307F84, id_, 0), "actor icon arguments"
        )
        before = mem(r, CACHE)
        key = self.mapping(self.take(0x174C28), "v1", id_)
        result = 0
        if self.pc in (0x174540, 0x174770):
            result = 1 if self.pc == 0x174540 else 2
            self.compare(
                field(self.take(self.pc), "a0"), key & 0xFFFFFFFF, "uploaded key"
            )
        after = mem(self.take(0x174C80), CACHE)
        for engine in self.e:
            self.compare(result, engine.icon(id_, key, 0, before), "icon hit or miss")
        if result == 0:
            self.compare(after, before, "cache hit")
        elif result == 1:
            free = next(i for i in range(256) if half(before, i * 10) == -1)
            target = bytearray(before)
            struct.pack_into("<hhhBBB", target, free * 10, key, free, free, 32, 48, 0)
            self.compare(after, bytes(target), "filled icon slot")
        self.visits["loads" if result else "cached"] += 1
        self.keys.append((id_, key))

    def mapping(self, r, reg, id_):
        self.compare(field(r, reg), 0x456700 + 2 * id_, "icon lookup address")
        return half(mem(r, reg + ":2"))

    def actors(self):
        r = self.take(0x307F30)
        entry = bytearray(mem(r, "a0:1028"))
        for side in range(2):
            for member in range(8):
                item = self.take(0x307F6C)
                self.compare(
                    regs(item, "s0", "s2"), (side, member), "team member order"
                )
                self.compare(
                    field(item, "s3"),
                    field(r, "a0") + 1040 + 5312 * side + 4 * member,
                    "team pointer",
                )
                id_ = half(mem(item, "v1:196"), 192)
                if id_ >= 0:
                    self.icon(id_)
                else:
                    self.visits["absent"] += 1
        entry[1026] = (entry[1026] + 1) & 255
        self.compare(mem(self.take(0x307FB4), "s1:1028"), bytes(entry), "world cursor")

    def tile(self):
        r = self.take(0x174320)
        id_ = field(r, "a0") & 0xFFFF
        cache = mem(r, CACHE)
        key = self.mapping(self.take(0x174334), "v0", id_)
        wide = 0
        if self.pc == 0x174374:
            slot = self.take(0x174374)
            ix = next(i for i in range(256) if half(cache, i * 10) == key)
            self.compare(field(slot, "v0"), 0x61BFC4 + ix * 10, "slot address")
            self.compare(
                mem(slot, "v0:2"), cache[ix * 10 + 4 : ix * 10 + 6], "slot number"
            )
            flags = self.take(0x1743B0)
            self.compare(field(flags, "v1"), 0x7B9B4A + 68 * id_, "wide flag address")
            wide = mem(flags, "v1:1")[0]
            self.visits["wide" if wide else "normal"] += 1
        else:
            self.visits["missing"] += 1
        end = self.take(0x174480)
        self.compare(field(end, "a1"), field(r, "a1"), "tile buffer")
        for e in self.e:
            rc, dst = e.tile(id_, key, wide, cache, mem(r, "a1:24"))
            self.compare(field(end, "v0"), rc, "tile return code")
            self.compare(mem(end, "a1:24"), dst, "tile descriptor")

    def hit(self):
        r = self.take(0x18F930)
        eq(field(r, "ra"), 0x30075C, "root command 7")
        result = feedback(self.take(0x30075C))
        self.feedback_at = r["frame"] - self.meta["start"]
        for e in self.e:
            self.compare(
                result,
                e.hit(regs(r, "a0", "a1", "a2", "a3", "t0", "t1")),
                "channel timings",
            )
        self.compare(
            feedback(self.take(0x300784)),
            b"\x00\xff\x00\xff" + result[4:],
            "channel levels",
        )

    def portrait_state(self, row, expected, decoder=False):
        raw = mem(row, PORT)
        # These five counters and three pointers are written by the helpers.
        (
            phase,
            reads,
            copies,
            busy,
            pid,
            kind,
            out,
            request,
            _,
            pending,
            _,
            flag,
            token,
            destination,
        ) = expected
        ids, styles, pool = self.stack
        values = tuple(word(raw, off) for off in (136, 120, 128, 0, 104, 112, 44))
        self.compare(
            values,
            (
                phase,
                reads,
                copies,
                busy,
                ids + 4 * pid,
                styles + 4 * kind,
                pool + 0x4200 * out,
            ),
            "portrait counters and pointers",
        )
        if request != -1:
            self.compare(
                word(raw, 88), 0x61E490 if pending & 1 else 0x61E4A0, "requested buffer"
            )
        if decoder:
            state = mem(row, DECODER)
            self.compare(word(state, 88), flag, "decoder status")
            if destination != -1:
                self.compare(
                    (word(state, 0), word(state, 8)),
                    (token & 0xFFFFFFFF, pool + 0x4200 * destination),
                    "decoder transfer",
                )

    def issue(self, expected):
        _, _, _, _, _, _, out, request, kind, n, *_ = expected
        if request == -1:
            return
        r = self.take(0x181A80)
        self.compare(
            regs(r, "a0", "a1", "a2", "a3", "t0", "t1", "t2"),
            (
                request & 0xFFFFFFFF,
                kind & 0xFFFFFFFF,
                0,
                0,
                self.stack[2] + 0x4200 * out,
                0xFFFFFFFF,
                n,
            ),
            "portrait read",
        )
        self.visits["reads"] += 1

    def begin(self):
        eq(self.state, None, "no active portraits")
        r = self.take(0x181FD0)
        n = field(r, "a3")
        if not 1 <= n <= 12:
            raise ValueError("portrait count")
        self.stack = regs(r, "a1", "a2", "a0")
        ids, styles = (mem(r, k)[: 4 * n] for k in ("a1:48", "a2:48"))
        states = [e.begin(ids, styles) for e in self.e]
        eq(states[0], states[1], "two portrait initializers")
        self.state = states[0][1]
        self.issue(self.state)
        self.portrait_state(self.take(0x182058), self.state)
        self.visits["portraits"] += n
        if n > 1:
            self.visits["multi"] += 1

    def advance(self):
        if self.state is None:
            raise ValueError("no active portrait request")
        r = self.take(0x182060)
        self.portrait_state(r, self.state)
        phase = self.state[0]
        decoder = word(mem(r, DECODER), 88)
        raw = mem(r, PORT)
        ix = word(raw, 88) - 0x61E450
        if ix not in (64, 80):
            raise ValueError("input buffer")
        source = word(raw, ix + 4)
        busy = 0
        if phase == 0 or decoder == 2:
            busy = field(self.take(0x182098 if phase == 0 else 0x18218C), "v0")
        states = [e.advance(busy, decoder, source) for e in self.e]
        eq(states[0], states[1], "two portrait readers")
        rc, expected = states[0]
        release = expected[10]
        if release != -1:
            pos = 0x1821C4 if not rc else [0x182224, 0x18223C][release]
            self.take(pos)
            self.visits["releases"] += 1
        self.issue(expected)
        result = self.take(0x1822F8)
        self.compare(field(result, "v0"), rc, "portrait return")
        self.portrait_state(result, expected, True)
        self.state = expected if rc else None

    def order(self):
        if self.case != "jp_feedback":
            raise ValueError("unexpected control")
        r = self.take(self.pc)
        pc = field(r, "pc")
        if pc == 0x4142B0:
            self.actions[field(r, "a0")] = (field(r, "a1"), mem(r, "a2:1")[0])
        elif pc == 0x4453B0:
            slot, value = self.actions[field(r, "s0")]
            self.compare(
                mem(r, "s0:6"),
                bytes([1, 0, slot, value & 15, value >> 4 & 7, value >> 7]),
                "packed action",
            )
            self.orders[field(r, "s1")] = value
        elif pc == 0x448930:
            key = field(r, "a0")
            value = self.orders[field(r, "a2")] >> 7
            self.compare((word(mem(r, "a2:84"), 32) >> 3) & 1, value, "action flag")
            end = self.take(0x448B10)
            eq(field(end, "t8"), key, "hit record pointer")
            self.compare(mem(end, "t8:32")[24], value, "hit kind")
            self.hits[key] = value
        elif pc == 0x2ECED0:
            self.compare(regs(r, "a1", "a2"), (2, 1), "normal mode and feedback")
        elif pc == 0x300710:
            value = self.hits[field(r, "s5")]
            self.compare(mem(r, "s5:32")[24], value, "root command hit")
            if value:
                gate = self.take(0x30073C)
                self.compare(
                    (gate["frame"], field(gate, "v0"), word(mem(gate, "@68b5b8:4"), 0)),
                    (r["frame"], 1, 1),
                    "feedback gate",
                )
                eq(self.next["frame"], r["frame"], "feedback frame")
                self.hit()
        else:
            raise ValueError(f"orphan feedback event at {pc:#x}")

    def verify(self):
        returned = False
        while self.pc is not None:
            if self.pc in CONTROL:
                self.order()
            elif self.pc in (0x30F180, 0x30F1B0):
                self.files()
            elif self.pc == 0x2E89C0:
                self.pool()
            elif self.pc == 0x307F30:
                self.actors()
            elif self.pc == 0x174320:
                self.tile()
            elif self.pc == 0x18F930:
                self.hit()
            elif self.pc == 0x181FD0:
                self.begin()
            elif self.pc == 0x182060:
                self.advance()
            elif self.pc == 0x181A80 and not self.visits["0x440720"]:
                # The settings screen can still have an avatar request
                # pending at the start of a saved state.
                eq(field(self.take(0x181A80), "ra"), 0x1D7144, "pre-battle avatar")
                self.visits["menu_avatar"] += 1
            elif self.pc in (0x432048, 0x440720, 0x143BA8):
                r = self.take(self.pc)
                if returned:
                    raise ValueError("events past viewer return")
                if (
                    self.visits["0x143ba8"]
                    and field(r, "pc") == 0x432048
                    and not field(r, "s0")
                ):
                    eq(field(r, "v0"), 0x42EB20, "settings return")
                    eq(
                        r["frame"] - self.meta["start"],
                        self.meta["returned"],
                        "return frame",
                    )
                    returned = True
            else:
                raise ValueError(
                    f"{self.case}: unexpected event {self.index} at {self.pc:#x}"
                )
        v = self.visits
        if self.case == "jp_feedback":
            eq(
                (
                    len(self.actions),
                    len(self.orders),
                    len(self.hits),
                    sum(self.hits.values()),
                    v["0x300710"],
                    v["0x18f930"],
                ),
                (5, 5, 5, 1, 5, 1),
                "single flagged hit",
            )
        if self.case == "jp_wide" and not v["wide"]:
            raise ValueError("wide branch not observed")
        if self.case == "boot":
            eq((v["0x30f180"], v["0x30f1b0"]), (10, 10), "boot resources")
            eq(
                [v for _, flag, v in self.seen if flag < 0],
                list(range(18, 28)),
                "file handles",
            )
        else:
            eq(
                [name for name, flag, v in self.seen if flag == 0 and v],
                ["btl/siPi.bin", "btl/siRb.bin", "btl/siWp.bin", "btl/siBg.bin"],
                "asset indices",
            )
        if self.case != "boot":
            eq(returned, True, "returned to menu")
            eq((v["0x440720"], v["0x143ba8"]), (1, 1), "viewer start/return")
            eq([v[f"pool{s}"] for s in (8, 64, 512)], [1, 1, 1], "three pools")
            eq(v["reads"], v["portraits"], "read count")
            eq(v["reads"], v["releases"], "release count")
            eq(self.state, None, "finished portraits")
            eq(
                v["absent"] + v["cached"] + v["loads"],
                16 * v["0x307f30"],
                "preload members",
            )
        return dict(
            case=self.case,
            disc=self.meta["disc"],
            frames=self.meta["returned"],
            checked=self.meta["checked"],
            changed=len(self.meta["differences"]),
            file_ids=v["0x30f180"],
            indices=v["0x30f1b0"],
            pools=v["0x2e89c0"],
            links=N * v["0x2e89c0"],
            stage34=v["0x307f30"],
            absent=v["absent"],
            cached=v["cached"],
            loads=v["loads"],
            regular=v["normal"],
            wide=v["wide"],
            miss=v["missing"],
            batches=v["0x181fd0"],
            multi=v["multi"],
            portraits=v["portraits"],
            polls=v["0x182060"],
            menu=v["menu_avatar"],
            hits=v["0x18f930"],
            feedback=self.feedback_at or 0,
            sha256=self.h.hexdigest(),
            seed=self.meta.get("seed", ""),
            joined=self.meta["joined"],
        )


def verify(root, joined, cases):
    jp = image("jp")
    ranges = joined_ranges(joined.read_bytes(), jp, *specs())
    checked = sum(map(len, ranges.values()))
    rows = []
    with tempfile.TemporaryDirectory() as folder:
        engines = [Helpers(folder, opt) for opt in ("-O0", "-O2")]
        for case in cases:
            path = root / case
            meta = json.loads((path / "meta.json").read_text())
            disc = "jp" if case in ("jp", "jp_wide", "jp_feedback", "boot") else "v4"
            eq((meta["case"], meta["disc"]), (case, disc), "disc and case")
            eq(meta["joined"], sha256(joined.read_bytes()).hexdigest(), "linked ELF")
            eq(meta["checked"], checked, "readback length")
            target = image(disc)
            changes = code_check(target, target, ranges)
            eq(meta["differences"], [list(r) for r in changes], "disc differences")
            for pc, _, _ in changes:
                if not 0x2E8CF0 <= int(pc, 0) < 0x30F180:
                    raise ValueError("modified helper")
            events = (
                map(json.loads, (path / "boot.jsonl").read_text().splitlines())
                if case == "boot"
                else records(path)
            )
            scanner = Replay(engines, meta, events)
            row = scanner.verify()
            print(
                case,
                row["links"],
                row["portraits"],
                row["regular"],
                row["wide"],
                row["hits"],
                flush=True,
            )
            rows.append(row)
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("joined", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--only", nargs="+", default=["boot", "jp"])
    args = p.parse_args()
    result = verify(args.root, args.joined, args.only)
    write(args.out, result)
