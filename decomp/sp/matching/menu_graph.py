"""Check the actual SP dispatch table, indirect call and direct menu call sites."""

import struct


FRAME = 0x431C80
DISPATCH = 0x432048
TABLE = 0x4A0970
INPUT = 0x763870
BASE = 0x100000


def inspect_menu(text, layout):
    """One edge past the frame and each of its sixteen indirect callees."""
    by_addr = {int(row["address"], 0): row for row in layout}
    handlers = struct.unpack_from("<16I", text, TABLE - BASE)
    if len(set(handlers)) != 16 or not all(h in by_addr for h in handlers):
        raise ValueError("invalid handler table")
    if struct.unpack_from("<I", text, TABLE + 64 - BASE)[0] != INPUT:
        raise ValueError("invalid input pointer after the handler table")
    edges = []
    indirect = []
    for source in (FRAME, *handlers):
        row = by_addr[source]
        for pc in range(source, source + int(row["size"]), 4):
            word = struct.unpack_from("<I", text, pc - BASE)[0]
            if word & 0xFC00003F == 9:
                indirect.append((pc, word))
            if word >> 26 not in (2, 3):
                continue
            target = ((pc + 4) & 0xF0000000) | ((word & 0x3FFFFFF) << 2)
            if source <= target < source + int(row["size"]):
                continue
            if target not in by_addr:
                raise ValueError(f"{pc:#x}: uncovered direct target {target:#x}")
            edges.append(
                dict(
                    caller=row["symbol"],
                    site=hex(pc),
                    callee=by_addr[target]["symbol"],
                    target=hex(target),
                )
            )
    if indirect != [(DISPATCH, 0x0040F809)]:
        raise ValueError(f"unexpected indirect calls: {indirect}")
    root = [e for e in edges if e["caller"] == by_addr[FRAME]["symbol"]]
    sizes = (
        len(root),
        len({r["target"] for r in root}),
        len(edges),
        len({r["target"] for r in edges}),
    )
    if sizes != (15, 14, 277, 110):
        raise ValueError(f"unexpected direct call counts: {sizes}")
    return handlers, edges
