"""Restricted EE integer replay of the SP demo decoder and indexed turn builder.

Only the JP code ranges below are executable. No device, graphics or system
interfaces are emulated. All data pointers observed in these paths fit in 32
bits. The high halves of saved registers are never read as data. Preserve
the widths of their stack slots, execute branch delay slots, and stop on any
unexpected control transfer. This is static evidence, independent of ARMSX2.
"""

import struct

CTX = 0x5A2C30
WORLD = 0x685870
TIMELINE = 0x75DC00
STACK = 0x1FFF000
MASK = 0xFFFFFFFF
CODE = (
    (0x2E9010, 0x2E95D0),  # two hit builders, packed record decoder
    (0x2EED30, 0x2EEE30),  # two HP/EN updates
    (0x2EF3B0, 0x2EF760),  # multiple and single targets
    (0x2F2EA0, 0x2F2EB0),  # clear a file reference
    (0x30D8F0, 0x30E088),  # through the final store to the timeline
)


def signed(x):
    return (x ^ 0x80000000) - 0x80000000


class IndexedReplay:
    def __init__(self, jp):
        self.mem = bytearray(0x2000000)
        self.mem[0x100000 : 0x100000 + len(jp)] = jp
        self.words = {}
        for start, end in CODE:
            for pc in range(start, end, 4):
                w = struct.unpack_from("<I", self.mem, pc)[0]
                self.words[pc] = (
                    w >> 26,
                    (w >> 21) & 31,
                    (w >> 16) & 31,
                    (w >> 11) & 31,
                    w & 65535,
                    (w & 32767) - (w & 32768),
                    w,
                )
        self.reads = []
        self.writes = []

    def run(self, pc, stop, arg, other=0, *, trace=False):
        r = [0] * 32
        r[4], r[5], r[29] = arg, other, STACK
        self.mem[STACK - 2048 : STACK] = bytes(2048)
        m = self.mem
        next_pc = pc + 4
        for _ in range(20000):
            if pc == stop:
                return
            if pc not in self.words:
                raise ValueError(f"unexpected indexed control transfer to {pc:#x}")
            op, s, t, d, imm, delta, word = self.words[pc]
            a, b = r[s], r[t]
            following = next_pc + 4
            if op in (0, 28):
                fn = word & 63
                if op == 28 and fn != 24:
                    raise ValueError(f"unexpected MMI at {pc:#x}")
                if fn == 0:
                    val = b << ((word >> 6) & 31)
                elif fn == 8:
                    following = a
                    val = 0
                elif fn == 24:  # mult and mult1 only use rd here
                    val = a * b
                elif fn in (33, 45):
                    val = a + b
                elif fn == 35:
                    val = a - b
                elif fn == 38:
                    val = a ^ b
                elif fn == 42:
                    val = int(signed(a) < signed(b))
                elif fn == 43:
                    val = int(a < b)
                else:
                    raise ValueError(f"unexpected ALU at {pc:#x}")
                r[d] = val & MASK
            elif op == 3:
                r[31] = pc + 8
                following = (word & 0x3FFFFFF) << 2
            elif op in (4, 5) or (op == 1 and t == 1):
                take = signed(a) >= 0 if op == 1 else (a == b) == (op == 4)
                if take:
                    following = pc + 4 + 4 * delta
            elif op in (9, 25):
                r[t] = (a + delta) & MASK
            elif op == 10:
                r[t] = int(signed(a) < delta)
            elif op == 11:
                r[t] = int(a < (delta & MASK))
            elif op == 12:
                r[t] = a & imm
            elif op == 14:
                r[t] = a ^ imm
            elif op == 15:
                r[t] = imm << 16
            else:
                addr = (a + delta) & MASK
                if op in (32, 36, 37, 35, 55, 30):
                    n = {32: 1, 36: 1, 37: 2, 35: 4, 55: 8, 30: 16}[op]
                    if addr % n or addr + n > len(m):
                        raise ValueError(f"read at {pc:#x} from {addr:#x}")
                    val = int.from_bytes(m[addr : addr + n], "little", signed=op == 32)
                    r[t] = val & MASK
                    if trace:
                        self.reads.append((pc, addr, n, r[t]))
                elif op in (40, 41, 43, 63, 31):
                    n = {40: 1, 41: 2, 43: 4, 63: 8, 31: 16}[op]
                    if addr % n or not 0x500000 <= addr <= len(m) - n:
                        raise ValueError(f"write at {pc:#x} to {addr:#x}")
                    m[addr : addr + n] = (b & ((1 << (8 * n)) - 1)).to_bytes(
                        n, "little"
                    )
                    if trace:
                        self.writes.append((pc, addr, n, b))
                else:
                    raise ValueError(f"unexpected opcode at {pc:#x}")
            r[0] = 0
            pc, next_pc = next_pc, following
        raise ValueError("indexed replay did not terminate")

    def decode(self, record, ptr, before, *, trace=False):
        if (
            len(before) != 4296
            or ptr % 16
            or not 0x800000 <= ptr <= STACK - 4096 - len(record)
        ):
            raise ValueError("invalid EE decoder input")
        self.mem[ptr : ptr + len(record)] = record
        self.mem[CTX : CTX + 4296] = before
        self.reads.clear()
        self.writes.clear()
        self.run(0x2E9170, 0, ptr, CTX, trace=trace)
        return bytes(self.mem[CTX : CTX + 4296])

    def plan(self, decoded, before, *, trace=False):
        if (
            len(decoded) != 4296
            or len(before) != 2816
            or decoded[4272]
            or not decoded[4289]
        ):
            raise ValueError("expected indexed playback with supplied reactions")
        self.mem[WORLD : WORLD + 23888] = bytes(23888)
        struct.pack_into("<I", self.mem, 0x75A970, CTX)
        self.mem[CTX : CTX + 4296] = decoded
        self.mem[TIMELINE : TIMELINE + 2816] = before
        # JAL to setup_hud at 0x30E080 has a delay-slot store to size.
        self.run(0x30D8F0, 0x3078B0, WORLD, trace=trace)
        return bytes(self.mem[TIMELINE : TIMELINE + 2816])
