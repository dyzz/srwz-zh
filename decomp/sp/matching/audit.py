"""Check a joined RE1-B ELF, run byte mutations and survey rebased jump tables."""

import argparse
import struct
from collections import Counter
from pathlib import Path

import match
from menu_graph import BASE, inspect_menu

MUTATIONS = {
    0x4117F0: "branch displacement",
    0x411810: "zero extension in branch delay slot",
    0x411834: "default slot call",
    0x411838: "call delay slot",
    0x41185C: "function alignment",
    0x432048: "dispatch jalr",
    0x49FF16: "last byte of mode map",
    0x4A0970: "handler pointer",
    0x4A09B0: "input pointer",
    0x4C363C: "alignment between two switch tables",
    0x4CACF9: "last byte of small data",
}


WORLD_MUTATIONS = {
    0x30177C: "fade endpoint from f13",
    0x301898: "timing flag",
    0x30B91C: "stage 17 layer gate",
    0x30C3F8: "stage 46 actor projection",
    0x30E8A8: "world jump register",
    0x30EB84: "stage 46 call delay slot",
    0x30EC30: "unpatched layer submission",
    0x30EF8C: "world exit opacity",
    0x4B4340: "assertion slot",
    0x4B43FB: "final byte of world switch",
}


def negative_tests(elf, text, layout, tables):
    """Change private bytearrays only. The original and rebuilt files are read-only."""
    match.joined_ranges(elf, text, layout, tables)
    mutations = MUTATIONS.copy()
    if any(r["symbol"] == "battle_tick" for r in layout):
        mutations.update(WORLD_MUTATIONS)
    if any(r["symbol"] == "tick_scene" for r in layout):
        mutations.update(
            {
                0x304470: "standard cut-in gate",
                0x304E10: "triple attack clears gate",
                0x306684: "scene switch bound",
                0x3069E0: "actor layer comparison",
                0x4B42D8: "shared scene command 30",
                0x4B42E7: "final byte of scene switch",
            }
        )
    if any(r["symbol"] == "exclude_speaker" for r in layout):
        mutations.update(
            {
                0x2F0498: "speaker rule switch bound",
                0x4B3D64: "speaker rule 5 default label",
                0x4B3D87: "last byte of speaker case table",
            }
        )
    if any(r["symbol"] == "append_cue" for r in layout):
        mutations[0x2F1D50] = "dialogue fallback range"
    if any(r["symbol"] == "draw_dialogue" for r in layout):
        mutations[0x2F20C0] = "dialogue resource guard"
    if any(r["symbol"] == "tick_actor" for r in layout):
        mutations.update(
            {
                0x302538: "actor travel threshold",
                0x302CDC: "actor header distance multiplier",
                0x30313C: "actor state bound",
                0x306D48: "shadow enable bit",
                0x30716C: "HUD strip width",
                0x307A80: "lower HUD visibility",
                0x4B416F: "final byte of actor switch",
            }
        )
    if any(r["symbol"] == "compose_scene" for r in layout):
        mutations.update(
            {
                0x2F251C: "projected minimum X",
                0x2F2844: "actor scene scale",
                0x2F305C: "key frame scale",
                0x2F55D4: "depth bin limit",
                0x2FD0CC: "sprite dispatch",
                0x2FD1D4: "scene scissor packet",
            }
        )
    if any(r["symbol"] == "combine_matrix" for r in layout):
        mutations.update(
            {
                0x2F3384: "copy current key into interpolation destination",
                0x2F33EC: "key interpolation mask",
                0x2F47F8: "color reciprocal",
                0x2F4D20: "second rotated matrix column",
                0x2F4E08: "parent matrix vector",
                0x2FD660: "point vector store in return delay slot",
            }
        )
    if any(r["symbol"] == "tick_child" for r in layout):
        mutations.update(
            {
                0x2FF5DC: "part camera selection",
                0x2FF6E8: "remaining playback count",
                0x2FF9E8: "background texture binding",
                0x300840: "second shadow type in delay slot",
                0x300B64: "actor parent selector",
                0x300E70: "channel suppression flag",
                0x3012BC: "shadow parent matrix offset in delay slot",
                0x3015E0: "second view pass",
                0x4B3F98: "final child group",
                0x4B3FBF: "final byte of root commands",
            }
        )
    if any(r["symbol"] == "start_battle" for r in layout):
        mutations.update(
            {
                0x3099A0: "shared target slot",
                0x30A4D4: "turn builder queues the scene idle command",
                0x30B748: "signed distance before standby override",
                0x30B74C: "opposite side standby override",
                0x30CB10: "target descriptor read after first copy",
                0x30D320: "paired target active X",
                0x30D8B4: "additional target shot base in the delay slot",
                0x30E52C: "opening mask command",
                0x30E778: "turn builder queued after the opening",
            }
        )
    if any(r["symbol"] == "build_timeline" for r in layout):
        mutations.update(
            {
                0x2EED70: "source EN cost",
                0x2EEE04: "target extra EN cost",
                0x2EEEC0: "quarter HP boundary",
                0x2EEF04: "three quarters HP boundary",
                0x2EF190: "second target cost in a split",
                0x2EF490: "reaction source selector",
                0x2EF6C0: "consume the charge once",
                0x30DB14: "actor mark reset",
                0x30DF30: "second target index in the branch delay slot",
                0x30DF60: "first target index after destruction",
            }
        )
    if any(r["symbol"] == "phase_play" for r in layout):
        mutations.update(
            {
                0x2E8FD8: "two offsets per indexed animation",
                0x2E9258: "stride between packed pilots",
                0x2E9644: "next phase after file load",
                0x2E99F4: "split weapon lookup",
                0x2E9BC0: "world constructor call",
                0x2E9CC8: "advance indexed animation",
                0x2E9D70: "end of animation list result",
                0x2E9EB0: "file wait phase store",
                0x2ECFF0: "select OP input",
                0x2ED0F0: "allocate animation node pool",
                0x2ED31C: "part stride",
                0x487660: "demo side inversion",
                0x4876E3: "last demo hit form",
                0x4B3C59: "OP cue mode",
            }
        )
    if any(r["symbol"] == "draw_target_c" for r in layout):
        mutations.update(
            {
                0x2EABB0: "meter digit spacing",
                0x2EAED8: "quarter meter threshold",
                0x2EAF00: "tenth meter threshold",
                0x2EB098: "fourth notice transform",
                0x2EB9D0: "rotate target plate",
                0x2EC704: "submit target meters",
                0x2ECBF0: "three ordinary target slots",
                0x2EDD64: "damage alpha before matrix composition",
                0x2EE3E8: "secondary number self-copy",
                0x2EE848: "second icon threshold",
                0x2EECD4: "panel final zoom",
                0x487990: "target offset",
                0x4B39F8: "HP numeric limit",
                0x4B3A2C: "first target angle",
                0x4B3AB8: "critical meter color",
                0x4B3AD4: "interpolating state destination",
                0x4B3CC4: "damage fade duration",
                0x4B3D47: "last icon width",
            }
        )
    if any(r["symbol"] == "emit_mesh" for r in layout):
        mutations.update(
            {
                0x2FBC84: "map layer mask",
                0x2FBF74: "wrap vertical displacement",
                0x2FC1A4: "read horizontal scroll",
                0x2FC1DC: "wrap horizontal displacement",
                0x2FC388: "read left view bound",
                0x2FC3F8: "read tile index",
                0x2FC400: "map descriptor pointer",
                0x2FC4AC: "image page lookup",
                0x2FC504: "palette page lookup",
                0x2FC7A0: "strip or rectangle packet",
                0x2FCF10: "background parallax",
                0x2FCFFC: "advance scroll clock",
                0x487A50: "texture flush",
                0x487A70: "map AD register count",
            }
        )
    if any(r["symbol"] == "emit_sprite" for r in layout):
        mutations.update(
            {
                0x2F5850: "solid or texture path",
                0x2F58A0: "ALPHA fixed term",
                0x2F5950: "first corner transform",
                0x2F5A2C: "solid gradient endpoint order",
                0x2F65F4: "solid gradient axis",
                0x2F6C90: "VU fixed-point gradient vertex",
                0x2F8548: "explicit UV bounds",
                0x2F8598: "horizontal texture flip",
                0x2F85F8: "region clamp selector",
                0x2F87B0: "byte-sized bank key",
                0x2F87C0: "sprite picture lookup",
                0x2F8820: "sprite palette lookup",
                0x2F8864: "optional TEX2 write",
                0x2F8A00: "CLUT offset",
                0x2F8C14: "textured gradient branch",
                0x2F93A4: "textured gradient axis",
                0x2FAC4C: "sprite depth contribution",
                0x2FAD28: "left edge X equality test",
                0x2FAD34: "preserve forced triangle selector",
                0x2FB814: "VU rectangle fixed-point conversion",
                0x2FB970: "last VU strip vertex",
            }
        )
    if any(match.span_bounds(g) == match.CORE for g in match.spans(layout)):
        mutations.update(
            {
                0x2FE220: "align page after last lookup",
                0x2FE450: "last allocation cursor",
                0x2FEFF4: "root tag 6 override",
                0x2FF03C: "parent index in key header",
                0x2FF1DC: "reflected actor X",
                0x2FF2CC: "shadow depth in call delay slot",
                0x3059A8: "previous speaker action side",
                0x305BC4: "wide speaker selector",
                0x305E60: "role 2 before reaction",
                0x306200: "advance cue command",
                match.CORE[1] - 1: "last battle alignment byte",
            }
        )
        # Challenge each function and every nonempty alignment run, including
        # those without a selected semantic test. Never mutate files on disk.
        for r in layout:
            start = int(r["address"], 0)
            if match.CORE[0] <= start < match.CORE[1]:
                end = start + int(r["size"])
                aligned = (end + 15) & ~15
                if not any(start <= a < end for a in mutations):
                    mutations[start] = "entry " + r["symbol"]
                if end < aligned:
                    mutations.setdefault(aligned - 1, "alignment after " + r["symbol"])
    yield from check_mutations(elf, text, layout, tables, mutations)


def check_mutations(elf, text, layout, tables, mutations):
    sections = list(match.elf_sections(elf))
    for addr, kind in mutations.items():
        (offset,) = [
            pos + addr - va
            for _, ty, flags, va, pos, size in sections
            if ty == 1 and flags & 2 and va <= addr < va + size
        ]
        changed = bytearray(elf)
        changed[offset] ^= 1
        try:
            match.joined_ranges(changed, text, layout, tables)
        except ValueError as error:
            if f"DIFF {addr:#x} " not in str(error):
                raise
            yield dict(
                address=hex(addr), role=kind, result="detected", diagnostic=str(error)
            )
        else:
            raise AssertionError(f"missed mutation at {addr:#x}")


def signed(word):
    return (word & 0x7FFF) - (word & 0x8000)


def table_for(window, idx):
    """Recognize LUI, ADDIU, SLL, ADDU, LW and JR on the same registers.

    The scheduler can place the scale before or after the low half of the address.
    Require a self-contained table address. Exclude preloaded bases.
    """
    for j, high in enumerate(window):
        if high >> 26 != 15:
            continue
        upper = (high >> 16) & 31
        for k, low in enumerate(window[j + 1 :], j + 1):
            if low >> 26 != 9 or (low >> 21) & 31 != upper:
                continue
            base = (low >> 16) & 31
            for i, add in enumerate(window[k + 1 : -2], k + 1):
                if add & 0xFC0007FF != 0x21:
                    continue
                left, right, dest = (add >> 21) & 31, (add >> 16) & 31, (add >> 11) & 31
                if base not in (left, right):
                    continue
                scaled = left if right == base else right
                if ((idx << 16) | (scaled << 11) | (2 << 6)) not in window[:i]:
                    continue
                lw, jr = window[i + 1 : i + 3]
                if (
                    lw & 0xFFE0FFFF == 0x8C000000 | (dest << 21)
                    and jr == (((lw >> 16) & 31) << 21) | 8
                ):
                    return ((high & 65535) << 16) + signed(low)
    return None


def survey(text):
    """Conservative sample, not a claim to recover all switch statements."""
    words = struct.unpack(f"<{len(text) // 4}I", text)
    for i, insn in enumerate(words[:-15]):
        op = insn >> 26
        if op not in (8, 9) or not signed(insn) or not ((insn >> 21) & 31):
            continue
        idx = (insn >> 16) & 31
        check, branch = words[i + 1 : i + 3]
        count = check & 65535
        if check >> 26 != 11 or (check >> 21) & 31 != idx or not 1 <= count <= 4096:
            continue
        bound = (check >> 16) & 31
        if branch >> 26 != 4 or (branch >> 16) & 1023 != bound << 5:
            continue
        addr = table_for(words[i + 3 : i + 15], idx)
        if (
            addr is None
            or addr < BASE
            or addr & 3
            or addr + count * 4 > BASE + len(text)
        ):
            continue
        targets = struct.unpack_from(f"<{count}I", text, addr - BASE)
        if all(BASE <= t < BASE + len(text) and not t & 3 for t in targets):
            yield dict(
                address=hex(BASE + i * 4),
                opcode="addi" if op == 8 else "addiu",
                immediate=signed(insn),
                table=hex(addr),
                entries=count,
                first_target=hex(min(targets)),
                last_target=hex(max(targets)),
            )


def menu_references(text, layout):
    """Direct J/JAL and aligned address literals, with no reachability assumed."""
    watch = {0x430DB0, 0x430CE0, 0x4322F0, 0x431BC0, 0x414D30, 0x35B910}
    names = {int(r["address"], 0): r["symbol"] for r in layout}
    names[0x35B910] = "help_return"
    for index, (word,) in enumerate(struct.iter_unpack("<I", text)):
        site = BASE + 4 * index
        if word in watch:
            kind, target = "address", word
        elif word >> 26 in (2, 3) and (word & 0x3FFFFFF) << 2 in watch:
            kind, target = ("jal" if word >> 26 == 3 else "j"), (word & 0x3FFFFFF) << 2
        else:
            continue
        owner = next(
            (
                r["symbol"]
                for r in layout
                if int(r["address"], 0) <= site < int(r["address"], 0) + int(r["size"])
            ),
            "-",
        )
        yield dict(
            site=hex(site),
            kind=kind,
            owner=owner,
            target=hex(target),
            symbol=names[target],
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--elf", type=Path)
    source.add_argument("--iso", type=Path)
    parser.add_argument("joined", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--battle", action="store_true")
    args = parser.parse_args()
    text = match.reference(args)
    layout, tables = match.specs(args.battle)
    _, edges = inspect_menu(text, layout)
    failures = list(negative_tests(args.joined.read_bytes(), text, layout, tables))
    census = list(survey(text))
    out = args.out or args.joined.parent
    out.mkdir(parents=True, exist_ok=True)
    match.write_report(out / "negative.tsv", failures)
    match.write_report(out / "switches.tsv", census)
    match.write_report(out / "references.tsv", list(menu_references(text, layout)))
    print(len(edges), "direct calls,", len(failures), "mutations detected")
    print("Rebased jump tables", dict(Counter(r["opcode"] for r in census)))


if __name__ == "__main__":
    main()
