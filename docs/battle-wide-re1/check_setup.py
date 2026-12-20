"""Replay the EE choice editor and request builder with observed external calls."""

import ctypes as ct
import gzip
import struct
import subprocess
from collections import deque
from pathlib import Path

from capture_menu import (
    DIAG,
    MATCHING,
    REQUEST_FLAG,
    SLOTS_LEN,
    VALIDATE,
    validation_calls,
)

BOUNDARY = ct.CFUNCTYPE(ct.c_int, ct.c_uint, *([ct.c_ssize_t] * 4))
FULL = 3876
PREFIX = 1272
SIZES = {0x413E90: 18, 0x4142B0: 6}


def setup_oracle(td):
    out = Path(td) / "setup.dylib"
    units = ["validate", "clear_position", "history", "weapon", "weapon_flags"]
    subprocess.run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-Wno-unknown-pragmas",
            "-O2",
            "-shared",
            "-fPIC",
            "-I",
            str(MATCHING),
            str(Path(__file__).with_name("setup_oracle.c")),
            *(str(MATCHING / (unit + ".c")) for unit in units),
            "-o",
            str(out),
        ],
        check=True,
    )
    lib = ct.CDLL(str(out))
    lib.set_boundary.argtypes = [BOUNDARY]
    lib.validate.argtypes = [ct.c_void_p, ct.c_void_p]
    lib.clear_position.argtypes = [ct.c_void_p, ct.c_byte, ct.c_int]
    lib.undo_settings.argtypes = lib.redo_settings.argtypes = [ct.c_void_p]
    lib.attack_flags.argtypes = [ct.c_short, ct.c_short]
    lib.attack_flags.restype = ct.c_ubyte
    return lib


def eq(actual, expected, where):
    if actual != expected:
        if isinstance(actual, bytes) and isinstance(expected, bytes):
            i = next(
                (i for i, (a, b) in enumerate(zip(actual, expected)) if a != b),
                min(len(actual), len(expected)),
            )
            raise ValueError(
                f"{where} +{i:#x}: {actual[i : i + 12].hex()} != {expected[i : i + 12].hex()}"
            )
        raise ValueError(f"{where}: {actual} != {expected}")


def field(row, key):
    return int(row[key], 16)


def mem(row, key):
    return bytes.fromhex(row["mem"][key])


def part(rows, pc):
    found = [r for r in rows if field(r, "pc") == pc]
    eq(len(found), 1, hex(pc))
    return found[0]


def configuration(row, cfg, size):
    b = mem(row, f"@{cfg:x}:{size}")
    eq(len(b), size, "captured configuration")
    return b


def run_boundary(lib, handle, fn, *args):
    # ctypes cannot propagate Python exceptions through the C stack.
    errors = []

    @BOUNDARY
    def call(pc, *values):
        if not errors:
            try:
                return handle(pc, *values)
            except Exception as e:
                errors.append(e)
        return 0

    lib.set_boundary(call)
    try:
        result = fn(*args)
    finally:
        lib.set_boundary(BOUNDARY())
    if errors:
        raise errors[0]
    return result


class SetupReplay:
    def __init__(self, lib, path, cfg, segment):
        self.lib = lib
        self.cfg = cfg
        self.addr = ct.addressof((ct.c_ubyte * FULL).in_dll(lib, "setup"))
        self.diag = ct.addressof((ct.c_ubyte * 4).in_dll(lib, "diagnosis"))
        self.flag = ct.c_ubyte.in_dll(lib, "request_flag")
        self.calls = validation_calls(segment)
        self.cleared = None
        with gzip.open(path.with_suffix(".weapons.gz")) as f:
            table = f.read()
        indices = struct.unpack("<17913h", table[:SLOTS_LEN])
        if min(indices) < 0:
            raise ValueError("negative weapon index")
        eq(len(table), SLOTS_LEN + (max(indices) + 1) * 40, "weapon table")
        for name, data in (
            ("slots", table[:SLOTS_LEN]),
            ("weapons", table[SLOTS_LEN:]),
        ):
            ct.memmove(ct.addressof(ct.c_ubyte.in_dll(lib, name)), data, len(data))

    def attack_flags(self, unit, slot):
        if not -1 <= unit < 853:
            raise ValueError(f"bad attacker {unit}")
        return self.lib.attack_flags(unit, slot)

    def check_history(self, group, redo):
        entry, before, after, leave = (
            (0x4133A0, 0x413478, 0x413480, 0x413488)
            if redo
            else (0x413210, 0x413378, 0x413380, 0x413388)
        )
        row = part(group, entry)
        eq(field(row, "a0"), self.cfg, "history owner")
        buffers = [
            configuration(part(group, pc), self.cfg, FULL)
            for pc in (entry, before, after, leave)
        ]
        initial, pre, post, expected = buffers
        pos, limit = struct.unpack_from("<ii", initial, 3864)[::-1]
        if not (0 <= pos <= limit < 16 and 0 <= pos + (1 if redo else -1) <= limit):
            raise ValueError("invalid history position")
        ct.memmove(self.addr, initial, FULL)
        hit = []

        def boundary(pc, ptr, *_):
            eq((pc, ptr), (0x40F810, self.addr), "history rebuild")
            eq(ct.string_at(ptr, FULL), pre, "history before rebuild")
            # Team structures are outputs of the external rebuild, not of the editor.
            eq(pre[:660] + pre[1268:], post[:660] + post[1268:], "team rebuild scope")
            ct.memmove(ptr + 660, post[660:1268], 608)
            hit.append(pc)
            return 0

        run_boundary(
            self.lib,
            boundary,
            self.lib.redo_settings if redo else self.lib.undo_settings,
            self.addr,
        )
        eq(hit, [0x40F810], "history rebuild count")
        eq(ct.string_at(self.addr, FULL), expected, "history writeback")
        eq(expected[:158], expected[160:318], "applied history snapshot")
        return initial[:158], expected[:158]

    def check_clear(self, group):
        row = part(group, 0x411790)
        eq(field(row, "a0"), self.cfg, "clear owner")
        side, pos = field(row, "a1"), field(row, "a2")
        if side not in (0, 1) or pos not in (1, 2, 3, 4):
            raise ValueError("invalid clear index")
        eq(
            field(row, "ra"),
            (0x42EDA8, 0x42EDD8, 0x42EE08, 0x42EE38)[pos - 1],
            "position-specific clear caller",
        )
        initial = configuration(row, self.cfg, 158)
        before = configuration(part(group, 0x411840), self.cfg, 158)
        after = configuration(part(group, 0x411848), self.cfg, 158)
        offset = 0 if side else 76
        member = offset + 8 + pos * 12
        slot = offset + 68
        unit, pilot = struct.unpack_from("<II", initial, offset + 8)
        flags = 0
        pcs = [field(r, "pc") for r in group]
        eq(pcs.count(0x411804), int(pos <= 2), "TRI eligibility check")
        calls = [
            (field(r, "pc"), field(r, "ra"), field(r, "a0"))
            for r in group
            if field(r, "ra") in (0x411804, 0x41183C, 0x411848)
            and field(r, "pc") in (0x432A70, 0x432DC0, 0x40F810)
        ]
        expected_calls = []
        if pos <= 2:
            attack = part([r for r in group if field(r, "ra") == 0x411804], 0x432A70)
            eq(field(attack, "a1") & 255, initial[slot], "leader weapon argument")
            expected_calls.append((0x432A70, 0x411804, unit & 65535))
            flags = self.attack_flags(
                ct.c_short(unit).value, ct.c_byte(initial[slot]).value
            )
            ret = part(group, 0x411804)
            eq(flags, field(ret, "v0") & 255, "leader flags")
            eq(
                configuration(ret, self.cfg, 158)[member : member + 12],
                b"\xff" * 12,
                "member already cleared",
            )
        fallback = bool(flags & 4)
        for pc in (0x411814, 0x411824, 0x41183C):
            eq(pcs.count(pc), int(fallback), f"TRI path {pc:x}")
        if fallback:
            expected_calls.append((0x432DC0, 0x41183C, unit))
            eq(field(part(group, 0x411814), "v1"), 0, "leader index after delay slot")
            eq(field(part(group, 0x411824), "v0"), self.cfg + offset, "leader base")
        expected_calls.append((0x40F810, 0x411848, self.cfg))
        eq(calls, expected_calls, "clear callees and arguments")
        hit = []

        def boundary(pc, a, b, c, _):
            hit.append(pc)
            if pc == 0x432DC0:
                call = part([r for r in group if field(r, "ra") == 0x41183C], pc)
                eq((a, b, c), (unit, pilot, 0), "leader and main pilot")
                eq(
                    (a, b, c),
                    tuple(field(call, k) for k in ("a0", "a1", "a2")),
                    "default slot arguments",
                )
                return field(part(group, 0x41183C), "v0")
            eq((pc, a), (0x40F810, self.addr), "clear rebuild")
            eq(ct.string_at(a, 158), before, "clear before rebuild")
            return 0

        ct.memmove(self.addr, initial, 158)
        run_boundary(self.lib, boundary, self.lib.clear_position, self.addr, side, pos)
        eq(
            hit,
            ([0x432DC0] if fallback else []) + [0x40F810],
            "default slot call order",
        )
        eq(ct.string_at(self.addr, 158), after, "clear after rebuild")
        eq(after[member : member + 12], b"\xff" * 12, "cleared choice")
        if not fallback:
            eq(initial[slot], after[slot], "unchanged leader weapon")
        removed = struct.unpack_from("<h2xh", initial, member)
        if removed[0] < 0:
            raise ValueError("empty position was cleared")
        self.cleared = after
        return f"{side}/{pos}", flags, f"{initial[slot]}->{after[slot]}", *removed

    def check_validate(self, group):
        first = part(group, VALIDATE)
        last = part(group, 0x42F9B4)
        eq(
            (field(first, "a0"), field(first, "a1")),
            (self.cfg, 0),
            "validation arguments",
        )
        initial = configuration(first, self.cfg, PREFIX)
        if self.cleared is not None:
            eq(initial[:158], self.cleared, "cleared setup at confirmation")
        ct.memmove(self.addr, initial, PREFIX)
        ct.memmove(self.diag, mem(first, DIAG), 4)
        self.flag.value = mem(first, REQUEST_FLAG)[0]
        queue = deque()
        pending = None
        for r in group[group.index(first) + 1 : group.index(last)]:
            pc, ra = field(r, "pc"), field(r, "ra")
            # A return PC can also be a branch destination (e.g. 0x410cd8).
            # Only pair it with a callee whose return address we observed.
            if pc in self.calls and pending is not None:
                eq(field(pending, "ra"), pc, "return address")
                queue.append((pending, r))
                pending = None
            elif self.calls.get(ra) == pc:
                eq(pending, None, "overlapping calls")
                pending = r
        eq(pending, None, "missing return")
        count = len(queue)

        # Weapon classification runs in C using the table from this state.
        # Independently verify each of those results against the EE.
        def consume_flags():
            while queue and field(queue[0][0], "pc") == 0x432A70:
                args, ret = queue.popleft()
                got = self.attack_flags(
                    ct.c_short(field(args, "a0")).value,
                    ct.c_short(field(args, "a1")).value,
                )
                eq(got, field(ret, "v0") & 255, "validation weapon flags")

        def boundary(pc, a, b, c, d):
            consume_flags()
            row, ret = queue.popleft()
            where = hex(field(ret, "pc"))
            actual = field(row, "pc")
            if pc == 0x3C1540 and field(ret, "pc") == 0x411480:
                # v4 redirects the final music resolver. Its observed return
                # is an external input, just like the corresponding JP call.
                eq(actual, self.calls[0x411480], "music resolver")
            else:
                eq(pc, actual, where + " callee")
            out = configuration(ret, self.cfg, PREFIX)
            args = [field(row, f"a{i}") for i in range(4)]

            def ptr(x):
                return self.cfg + x - self.addr

            def copy(x, n):
                off = x - self.addr
                if not (318 <= off <= 660 - n):
                    raise ValueError("outside request")
                ct.memmove(x, out[off : off + n], n)

            if pc == 0x4138F0:
                eq(ptr(a), args[0], "request address")
                copy(a, 342)
            elif pc == 0x413B30:
                pass
            elif pc in (0x410080, 0x40F810):
                eq(ptr(a), args[0], "configuration address")
                if pc == 0x410080:
                    ct.memmove(a, out[:158], 158)
                else:
                    ct.memmove(a + 660, out[660:1268], 608)
            elif pc in SIZES:
                eq(ptr(a), args[0], where + " output offset")
                eq(
                    ct.string_at(self.diag, 4),
                    mem(row, DIAG),
                    where + " incoming diagnosis",
                )
                if pc == 0x413E90:
                    if self.addr <= b < self.addr + 158:
                        eq(ptr(b), args[1], where + " member address")
                    eq(ct.string_at(b, 12), mem(row, "a1:12"), where + " member")
                    eq(c, args[2] & 255, where + " membership")
                else:
                    eq(
                        (b, ptr(c)),
                        (ct.c_byte(args[1]).value, args[2]),
                        where + " order",
                    )
                    eq(ct.string_at(c, 1), mem(row, "a2:1"), where + " action")
                copy(a, SIZES[pc])
                ct.memmove(self.diag, mem(ret, DIAG), 4)
            elif pc == 0x433BE0:
                eq((ptr(b), c), (args[1], args[2]), "combination pilot")
                offset = args[0] - field(ret, "sp")
                if offset not in (584, 588):
                    raise ValueError("pilot return slot")
                ct.memmove(a, mem(ret, "sp:608")[offset : offset + 4], 4)
            elif pc == 0x4405C0:
                eq(list(map(ptr, (a, b, c, d))), args, "line lookup")
            elif pc == 0x434270:
                eq([a, b], [ct.c_byte(v).value for v in args[:2]], "weapon eligibility")
            else:
                eq(a, ct.c_short(args[0]).value, where + " argument")
            self.flag.value = mem(ret, REQUEST_FLAG)[0]
            eq(
                ct.string_at(self.addr, PREFIX),
                out,
                where + " intermediate configuration",
            )
            eq(
                ct.string_at(self.diag, 4),
                mem(ret, DIAG),
                where + " intermediate diagnosis",
            )
            return ct.c_int(field(ret, "v0")).value

        rc = run_boundary(self.lib, boundary, self.lib.validate, self.addr, None)
        consume_flags()
        eq(len(queue), 0, "unconsumed validation calls")
        eq(rc, ct.c_int(field(last, "v0")).value, "validation return")
        eq(
            ct.string_at(self.addr, PREFIX),
            configuration(last, self.cfg, PREFIX),
            "final battle request",
        )
        eq(ct.string_at(self.diag, 4), mem(last, DIAG), "final diagnostic")
        return rc, count, mem(last, DIAG).hex(), ct.string_at(self.addr + 318, 4).hex()
