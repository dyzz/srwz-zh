"""Battle world dispatch. Opcode 4 is an assertion in all three editions."""

from struct import unpack_from

from menu_graph import BASE

WORLD_TABLE = 0x4B4330
ASSERTION = 0x30EBD0
FIRST = 0x30E8B0
COMMIT = 0x30EBE8


def stages(data, addresses=None):
    """Return op -> (switch label, JAL destination) from a loaded EE segment."""
    if addresses is None:
        table, first, assertion, commit = WORLD_TABLE, FIRST, ASSERTION, COMMIT
        handlers = 0x307F20, 0x30E7B0
    else:
        table = addresses["world_cases"]
        tick = addresses["battle_tick"]
        first, assertion, commit = tick + 0x100, tick + 0x420, tick + 0x438
        handlers = addresses["hold_stage"], tick
    if table < BASE or len(data) < table - BASE + 204:
        raise ValueError("truncated world table")
    out = {}
    for op, label in enumerate(unpack_from("<51I", data, table - BASE)):
        if op == 4:
            if label != assertion:
                raise ValueError("invalid assertion label")
            continue
        if not first <= label < assertion or label & 15:
            raise ValueError(f"invalid label for opcode {op}")
        call, arg, branch, delay = unpack_from("<4I", data, label - BASE)
        # Each case passes the world in a0 and branches to the common layer loop.
        if call >> 26 != 3 or arg != 0x0220202D:
            raise ValueError(f"invalid handler call at {label:#x}")
        if branch != 0x10000000 | ((commit - label - 12) // 4) or delay:
            raise ValueError(f"invalid branch after opcode {op}")
        target = (call & 0x3FFFFFF) << 2
        if target & 15 or not handlers[0] <= target < handlers[1]:
            raise ValueError(f"unexpected stage target {target:#x}")
        out[op] = (label, target)
    if len({v[1] for v in out.values()}) != 50:
        raise ValueError("duplicate stage handler")
    return out
