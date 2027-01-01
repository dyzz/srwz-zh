"""Build an ISO with optional widescreen output from a multilingual Z disc, preserving its other features."""

import argparse
import hashlib
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
from build_builtin_cheats import MENU_BASE, symbols  # noqa: E402
from special_disc.vocal_bgm.build_image import make_header_room  # noqa: E402
from special_disc.iso_relocation import append_members, verify_relocation  # noqa: E402
from widescreen.gallery_data import wide_archive  # noqa: E402
from widescreen.disc import HEAPS, LanguagePatch, check_clear, heap_words  # noqa: E402
from zh_hant import assemble_dual as dual  # noqa: E402
from zh_hant.editions import EDITIONS, edition_inc  # noqa: E402

# Map-camera update call, its original callee, terrain and unit projection X,
# DISPLAY2 register write, and optional segment in the unused pre-subtitle gap.
LAYOUT = {
    "original": (
        0x14489C,
        0x140030,
        0x524F40,
        0x594220,
        0x10CB50,
        (0x78DC00, 0x790000),
    ),
    "best": (0x14489C, 0x140030, 0x525740, 0x594A20, 0x10CB50, (0x78DC00, 0x790000)),
    "sp": (0x145BCC, 0x140AE0, 0x5A41F0, 0x61BD10, 0x10CAE0, None),
}

# Full-screen effects: the calls that allocate the decoded chunk and read the packed one, the reader,
# the number of the effect being loaded, and the table of chunk offsets in EFF/VEFF2DX.BIN.
EFFECTS = {
    "original": (0x1A96F8, 0x1A9748, 0x1397D0, 0x5A0680, 0x419134),
    "best": (0x1A9AB8, 0x1A9B08, 0x1397D0, 0x5A0E80, 0x4198B4),
    "sp": (0x1AD488, 0x1AD4D8, 0x13A1F0, 0x62AA80, 0x4748B4),
}


def branch(address, link=True):
    return (0x0C000000 if link else 0x08000000) | (address >> 2)


def language_patch(source, lba, sectors):
    with source.open("rb") as stream:
        stream.seek(lba * 2048)
        return LanguagePatch(lba, stream.read(sectors * 2048))


def tool(name, *args):
    return subprocess.check_output(["mipsel-linux-gnu-" + name, *map(str, args)], text=True)


def assemble(work, defs, origin, *, includes=(), entry=None, hud=None):
    """viewport.S with `defs`, linked at `origin`: (program, HUD placed at `hud`, symbols)."""
    source, linked = Path(__file__).with_name("viewport.S"), work / "wide.elf"
    (work / "wide.inc").write_text("".join(f".equ {k},{v:#x}\n" for k, v in defs.items()))
    folders = [arg for folder in (work, *includes, source.parent) for arg in ("-I", folder)]
    tool("as", "-EL", "-mips3", "-mabi=o64", "--fatal-warnings", *folders, "-o", work / "wide.o", source)
    placed = [f"--section-start=.wide_hud={hud:#x}"] if hud else []
    tool("ld", "-EL", f"-Ttext={origin:#x}", *placed, "-e", entry or hex(origin), "-o", linked, work / "wide.o")

    def section(name, output):
        tool("objcopy", "-O", "binary", "-j", name, linked, work / output)
        return (work / output).read_bytes()
    return (section(".text", "wide.bin"), section(".wide_hud", "hud.bin") if hud else b"",
            symbols(tool("nm", linked)))


def caption_layout(elf, edition):
    """Identify the localized, screen-space caption quad in a file-backed segment."""
    address = (0x820000 if edition == "sp" else 0x790000) + 0x1C2C
    geometry = struct.pack("<I8h", 0x8019, -254, 82, 254, 82, 254, 102, -254, 102)
    if any(va <= address and address + len(geometry) <= va + size
           for _, _, va, _, size, *_ in elf.loads):
        from event_subtitles.native import MARKER
        if elf.get(address, len(MARKER)) == MARKER:
            return {}  # Native glyphs follow the regular HUD transform.
        if elf.get(address, len(geometry)) != geometry:
            raise ValueError("unexpected event caption geometry")
        return {"CAPTION_QUAD": address}
    return {}


def language_copies(disc, patches, member, added, sources):
    """`member` and the copies that the languages have instead, each with `added` behind it, in one file;
    and for the old sector of each copy its (first sector, sectors) in that file."""
    key, lba, _ = disc.vmap()[member]
    size, out, places = disc.m[member].size, bytearray(), {}
    if lba != disc.m[member].extent_lba:
        raise ValueError("the sector table does not match the directory")
    with disc.path.open("rb") as stream:
        for at in dict.fromkeys([lba, *(row[1] for patch in patches if (row := patch.row(key)))]):
            stream.seek(at * 2048)
            copy = stream.read(size)
            if any(source not in copy for source in sources):
                raise ValueError(f"a language has its own pictures in {member}")
            out += bytes(-len(out) % 2048)
            begin = len(out)
            out += copy + added
            places[at] = begin // 2048, -(-(size + len(added)) // 2048)
    return bytes(out), places


def graphics_layout(edition):
    map_call, update, terrain, unit, display, _ = LAYOUT[edition]
    hud_call, hud_submit, hud_chain, hud_arena = {
        "original": (0x1434F0, 0x135FD0, 0x523908, 0x49A6D0),
        "best": (0x1434F0, 0x135FD0, 0x524108, 0x49AED0),
        "sp": (0x1447F0, 0x136960, 0x5A2B88, 0x519950),
    }[edition]
    command, unit_menu, compass_vector = {
        "original": (0x35253C, 0x35131C, 0x3F99C0),
        "best": (0x352B3C, 0x35191C, 0x3FA140),
        "sp": (0x377A5C, 0x37697C, 0x4542F0),
    }[edition]
    # Overlay pass (SELECT help, captured-frame effects): its chain submission
    # and the state word its prologue loads (1 = captured frame, 2 = help).
    help_call, help_state = {
        "original": (0x1CD890, 0x5A3AD8),
        "best": (0x1CDC50, 0x5A42D8),
        "sp": (0x1D0F70, 0x62DEF8),
    }[edition]
    # Primary battle layer submission and horizontal tile rejection.
    battle_call, battle_draw, cull = {
        "original": (0x308730, 0x2F7060, 0x2F63A8),
        "best": (0x308B00, 0x2F7430, 0x2F6778),
        "sp": (0x30EC30, 0x2FD040, 0x2FC388),
    }[edition]
    # Spirit command panel: its slide distance, the two steps in, and its clip.
    slide, clip = {
        "original": (0x227BE0, 0x2275C8),
        "best": (0x227FA0, 0x227988),
        "sp": (0x22CB50, 0x22C538),
    }[edition]
    defs = dict(
        BATTLE_DRAW=battle_draw, BATTLE_CULL=cull,
        PANEL_SLIDE=slide, PANEL_CLIP=clip,
        HELP_STATE=help_state,
        MOVIE_PIXELS={"original": 0x59BF88, "best": 0x59C788, "sp": 0x624E88}[edition],
        COMPASS_VECTOR=compass_vector,
        HUD_CHAIN=hud_chain,
        HUD_ARENA=hud_arena,
        HUD_SUBMIT=hud_submit,
        REPORT_OBJECT={"original": 0x6D5D68, "best": 0x6D6568, "sp": 0x762998}[edition],
        TERRAIN_X=terrain,
        UNIT_X=unit,
        PROJECTION_UPDATE=update,
        DISPLAY_RETURN=display + 8,
    )
    hooks = {command: ("right_menu", True), unit_menu: ("right_menu", True),
             map_call: ("map_projection", True), hud_call: ("hud_submit", True),
             help_call: ("help_submit", True), display: ("display_output", False)}
    hooks[battle_call] = ("battle_layer", True)
    hooks[cull - 0x118] = ("battle_row", False)
    hooks.update({slide + 0x30: ("slide_width", True), clip: ("panel_clip", False),
                  slide + 0x150: ("slide_dim", True), slide + 0x1C8: ("slide_dim", True)})
    checks = {
        slide + 0x30: 0x8C480010, slide + 0x34: 0x24050280,  # lw t0,16(v0); li a1,640
        **{slide + at: 0x90440038 for at in (0x150, 0x1C8)},  # lbu a0,56(v0)
        **{slide + at + 4: 0x24840008 for at in (0x150, 0x1C8)},  # addiu a0,a0,8
        clip: 0x2673F942, clip + 4: 0x2A610280,  # addiu s3,s3,-1726; slti at,s3,640
        clip + 0x48: 0x2622FFFF, clip + 0x4C: 0x0002103C,  # addiu v0,s1,-1; dsll32 v0,v0,0
        cull - 0x118: 0x90E70016, cull - 0x114: 0x3144FFFF,
        battle_call: branch(battle_draw),
        cull: 0x8527021C, cull + 4: 0x0107382A,
        cull + 8: 0x14E002A7, cull + 12: 0,
        cull + 16: 0x8527021E, cull + 20: 0x00E3082A,
        help_call: branch(hud_submit),
        help_call - 0x614: 0x8C220000 | (help_state & 0xFFFF),  # lw v0,state(at)
        command: 0x0320F809,
        unit_menu: 0x0320F809,
        command + 4: 0x0200282D,
        unit_menu + 4: 0x0200282D,
        hud_call: branch(hud_submit),
        map_call: branch(update),
        display: 0xFCA30000,
        display + 4: 0xDE020020,
    }
    return defs, hooks, checks


def reserve(elf, edition, size_bytes):
    # The two native heap setup paths and the image-end pointer must agree.
    heap = HEAPS[edition]
    base = elf.word(heap.end)
    if base not in (heap.stock, heap.segment):
        raise ValueError(f"unsupported heap boundary {base:#x}")
    if any(
        v < base + size_bytes and v + size > base for _, _, v, _, _, size, _, _ in elf.loads
    ):
        raise ValueError("payload overlaps a loaded segment")
    for hi, lo in heap.setup:
        upper, lower = elf.word(hi), elf.word(lo)
        if upper >> 16 != 0x3C04 or lower >> 16 != 0x2484:
            raise ValueError("unrecognized heap initializer")
        old = ((upper & 65535) << 16) + struct.unpack(
            "<h", struct.pack("<H", lower & 65535)
        )[0]
        if old not in (base, base - heap.spare):
            raise ValueError("inconsistent heap boundary")
    # Keep initialization (including the SP scratch area) above the payload.
    end = base + size_bytes
    writes = heap_words(heap, end)
    if base == heap.stock:
        writes[heap.end] = end
    return base, writes


def build(edition, source, output, work, lang_build, *, replace=False):
    if output.exists() and not replace:
        raise FileExistsError(output)
    if source.resolve() == output.resolve():
        raise ValueError("widescreen output aliases the input disc")
    ed = EDITIONS[edition]
    _, _, _, _, display, extra = LAYOUT[edition]
    start, end = extra or ed.cave
    disc = dual.Disc(source)
    elf = dual.Elf(disc.read(ed.exe))
    old = symbols((lang_build / "symbols.txt").read_text())
    code = (lang_build / "hook.bin").read_bytes()
    if elf.get(ed.cave[0], len(code)) != code:
        raise ValueError("language build differs from the input disc")
    defs, graphics_hooks, checks = graphics_layout(edition)
    graphics_hooks[defs["BATTLE_CULL"]] = ("battle_cull", False)
    defs.update(caption_layout(elf, edition))
    pixels = Path(__file__).with_name("default-bezel.rgbx").read_bytes()
    if len(pixels) != 2 * 40 * 112 * 4:
        raise ValueError("expected two 40x112 RGBX bezel panels")
    # The emulator's Auto mode can recognize this disc even when new artwork
    # changes its ELF CRC. Keep the versioned descriptor at the heap boundary.
    descriptor_tag = b"SRWZAR01"
    descriptor_size = len(descriptor_tag) + 8
    # SP has no room for the full HUD routine in its language segment, the others none for gallery.S.
    # The music installer (vocal_bgm/build_image.py) derives the heap from the program's
    # size: keep this the smallest whole number of 4096-byte units that holds it.
    hud_budget = 4096
    segment_size = descriptor_size + len(pixels) + hud_budget
    segment_base, heap_writes = reserve(elf, edition, segment_size)
    pixel_base = segment_base + descriptor_size
    defs.update(BITMAP_BEZEL=1, BUILTIN_BITMAP=pixel_base)
    if edition == "sp":
        defs["EXTERNAL_HUD"] = 1
        defs["SP_EFFECTS"] = 1  # effects 260 and 302; the full HD pnach slot has no room
    # The 16:9 pictures of the stage events follow the archive's own chunks.
    alloc, read, reader, loading, table = EFFECTS[edition]
    defs.update(ARCHIVE_READ=reader, EFFECT_LOADING=loading)
    graphics_hooks.update({alloc: ("gallery_alloc", True), read: ("gallery_read", True)})
    checks.update({alloc: branch(0x1003D0), read: branch(reader)})
    member = "EFF/VEFF2DX.BIN"
    archive = disc.read(member)
    offsets = struct.unpack("<301I", elf.get(table, 301 * 4))
    if offsets[300] != len(archive) and edition != "sp":
        raise ValueError("unexpected effect table")
    added, chunks = wide_archive(archive, offsets)
    work.mkdir(parents=True, exist_ok=True)
    (work / "gallery.inc").write_text("gallery_chunks:\n" + "".join(
        "        .word   " + ",".join(map(str, row)) + "\n" for row in chunks) + "        .word   0\n")
    compass_vector = defs["COMPASS_VECTOR"]
    if elf.get(compass_vector, 12) != struct.pack("<3f", 2.6, -88.55, -129):
        raise ValueError("unexpected compass origin")
    if edition == "sp":
        # Expand into the verified blank file padding before the last program,
        # and into its 512-byte virtual gap for the settings and graphics code.
        phoff = struct.unpack_from("<I", elf.b, 28)[0]
        stride, count = struct.unpack_from("<HH", elf.b, 42)
        headers = (phoff + stride * i for i in range(count))
        (entry,) = (
            h for h in headers
            if struct.unpack_from("<I", elf.b, h)[0] == 1
            and struct.unpack_from("<I", elf.b, h + 8)[0] == start
        )
        _, off, va, _, size, mem, _, align = struct.unpack_from("<8I", elf.b, entry)
        grow = 512
        other_loads = [segment for segment in elf.loads if segment[2] != va]
        if (
            size != mem or va + size != end or off + size != len(elf.b)
            or off < grow or grow % max(align, 1) or any(elf.b[off - grow : off])
            or any(v < end + grow and va < v + m for _, _, v, _, _, m, _, _ in other_loads)
            or any(f < off and off - grow < f + n for _, f, _, _, n, _, _, _ in other_loads)
        ):
            raise ValueError("unexpected SP program boundaries")
        elf.b[off - grow : off + size] = elf.b[off : off + size] + bytes(grow)
        struct.pack_into("<I", elf.b, entry + 4, off - grow)
        struct.pack_into("<II", elf.b, entry + 16, size + grow, size + grow)
        elf = dual.Elf(elf.b)
        end += grow
    # Stock save flow: slot 1, sceMcFormat(0, 0) after rechecking the card.
    format_call = {"original": 0x18E590, "best": 0x18E930, "sp": 0x1902A0}[edition]
    checks[format_call] = branch(ed.hook["MC_FORMAT"])
    checks[format_call + 4] = 0x0000282D  # move a1,zero
    # Native question 2 has two choices, with choice 1 (No) initially selected.
    if elf.get(ed.hook["MSG_ATTR"] + 2 * 7, 3) != bytes((0, 3, 1)):
        raise ValueError("unexpected native format question or default selection")
    checks.update({
        ed.boot_site[0]: branch(old["lang_hook"]),
        ed.title_site[0]: branch(old["title_hook"]),
    })
    for addr, word in checks.items():
        if elf.word(addr) != word:
            raise ValueError(f"unexpected instruction at {addr:#x}")
    work.mkdir(parents=True, exist_ok=True)
    params = {
        k: int(v, 0)
        for k, v in re.findall(
            r"\.equ\s+(\w+),\s*(\w+)", (lang_build / "params.inc").read_text()
        )
    }
    if extra:
        defs["SHARED_LANG"] = old["lang"]  # existing cheat and language consumers
    (work / "edition.inc").write_text(edition_inc(ed))
    books = {
        k: TOOLS.parent / "config" / folder / "zh-release-font-assignments.json"
        for k, folder in [("sc", "encoding"), ("tc", "zh-hant/encoding")]
    }
    dual.MESSAGES = dual.panel_messages(params["LANGS"])
    (work / "messages.inc").write_text(dual.codebook_messages(books))
    lines = []
    for lang, path in books.items():
        codes = dual.codebook_codes(path)
        items = [
            (f"aspect_label_{lang}", "画面比例：" if lang == "sc" else "畫面比例：")
        ]
        if lang == "sc":
            items += [("aspect_classic", "４：３　"), ("aspect_wide", "１６：９")]
        for label, text in items:
            raw = b"".join(
                bytes.fromhex(codes[c]) if c in codes else c.encode("cp932")
                for c in text
            )
            lines.append(f"{label}: .byte " + ",".join(map(str, raw + b"\0")))
    (work / "aspect_text.inc").write_text("\n".join(lines) + "\n")

    payload, hud, sy = assemble(work, defs, start, includes=(lang_build, TOOLS / "zh_hant"), entry="lang_hook",
                                hud=pixel_base + len(pixels))
    if len(payload) > end - start:
        raise ValueError("payload exceeds reserved RAM")
    if extra:
        # Move the file backing of the Latin segment to the ELF tail. Its VA and
        # existing data stay identical; no spare program-header slot is needed.
        ph = struct.unpack_from("<I", elf.b, 28)[0]
        count = struct.unpack_from("<H", elf.b, 44)[0]
        headers = [ph + i * 32 for i in range(count)]

        def owns_language_program(header):
            kind, _, address, _, length, *_ = struct.unpack_from("<8I", elf.b, header)
            return kind == 1 and address <= ed.cave[0] < address + length

        (head,) = [header for header in headers if owns_language_program(header)]
        _, off, va, _, size, memsize, _, align = struct.unpack_from("<8I", elf.b, head)
        if (
            size != memsize
            or va + size > start
            or any(
                v != va and v < start + len(payload) and va < v + m
                for _, _, v, _, _, m, *_ in elf.loads
            )
        ):
            raise ValueError("no room after Latin segment")
        newoff = len(elf.b) + (va - len(elf.b)) % max(4096, align)
        olddata = elf.b[off : off + size]
        elf.b.extend(
            bytes(newoff - len(elf.b)) + olddata + bytes(start - va - size) + payload
        )
        struct.pack_into("<I", elf.b, head + 4, newoff)
        struct.pack_into(
            "<II",
            elf.b,
            head + 16,
            start - va + len(payload),
            start - va + len(payload),
        )
        elf = dual.Elf(elf.b)
    elf.put(start, payload)
    writes = dict(heap_writes)
    if edition == "sp":
        menu_address = MENU_BASE[edition]
        # Older SP discs end their file-backed gallery segment before this address.
        if any(v <= menu_address < v + size for _, _, v, _, size, *_ in elf.loads):
            for i, label in enumerate(("lang", "set_msg", "restore_msg")):
                address = menu_address + 4*i
                if elf.word(address) != old[label]:
                    raise ValueError("SP cheat menu language imports do not match this disc")
                writes[address] = sy[label]
    writes[display + 4] = 0
    for addr, label, link in [
        (ed.boot_site[0], "lang_hook", True),
        (ed.title_site[0], "title_hook", True),
        *((addr, *target) for addr, target in graphics_hooks.items()),
    ]:
        writes[addr] = branch(sy[label], link)
    patches = [language_patch(source, params[p + "_LBA"], params[p + "_SECTORS"]) for p in ("PATCH", "PATCH2")]
    effects, copies = language_copies(disc, patches, member, added, [archive[offsets[n]:offsets[n + 1]] for n, *_ in chunks])
    check_clear(patches, [*((a, a + 4) for a in (*checks, *writes, compass_vector)),
                          (segment_base, segment_base + segment_size), (start, end)])
    for address, word in writes.items():
        elf.putw(address, word)
    ph = struct.unpack_from("<I", elf.b, 28)[0]
    count = struct.unpack_from("<H", elf.b, 44)[0]
    headers = [struct.unpack_from("<8I", elf.b, ph + 32 * i) for i in range(count)]
    image, _ = make_header_room(elf.b, ph, count, headers)
    segment = descriptor_tag + struct.pack("<II", sy["wide_enabled"], 0) + pixels
    if not 0 < len(hud) <= hud_budget:
        raise ValueError("HUD exceeds reserved RAM")
    segment += hud
    offset = len(image) + (segment_base - len(image)) % 4096
    image.extend(bytes(offset - len(image)) + segment)
    struct.pack_into("<8I", image, ph + 32 * count, 1, offset, segment_base,
                     segment_base, len(segment), len(segment), 7, 64)
    struct.pack_into("<H", image, 44, count + 1)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        staged = Path(temp) / "image.iso"
        subprocess.run(["cp", "-c", source, staged], check=True)
        members = {ed.exe: bytes(image), member: effects}
        proof = append_members(
            staged, disc.m, members,
            allowed_udf={ed.exe, "EFF/VEFF2DX.BIN"} if extra else None,
            catalog_policy="inherit",
        )
        verify_relocation(staged, disc.m, members, proof)
        with staged.open("r+b") as stream:
            for patch in patches:
                if row := patch.row(disc.vmap()[member][0]):
                    at, sectors = copies[row[1]]
                    patch.repoint(row[0], proof["changes"][member][0] + at, sectors)
                    stream.seek(patch.lba * 2048)
                    stream.write(patch.data)
        final = dual.Disc(staged)
        final_elf = dual.Elf(final.read(ed.exe))
        if final_elf.get(segment_base, len(segment)) != segment:
            raise ValueError("widescreen segment readback mismatch")
        words = {hex(address): final_elf.word(address) for address in writes}
        if any(words[hex(address)] != value for address, value in writes.items()):
            raise ValueError("widescreen ELF readback mismatch")
        default = final_elf.word(sy["wide_enabled"])
        if default != 0:
            raise ValueError("unexpected widescreen default")
        effect = final.read(member)
        if effect != effects:
            raise ValueError(f"{member} differs from input")
        report = {"edition": edition, "input": dual.disc_identity(source),
                  "output": dual.disc_identity(staged), "elf_words": words,
                  "wide_enabled": {"address": sy["wide_enabled"], "default": default},
                  "members": {member: {"size": len(effect), "sha256": hashlib.sha256(effect).hexdigest()}}}
        receipt = Path(temp) / "verified.json"
        receipt.write_text(json.dumps(report, indent=2) + "\n")
        dual.publish(staged, output, receipt, output.with_suffix(".receipt.json"))
    (work / "symbols.json").write_text(json.dumps(sy, indent=2))
    print(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition", choices=LAYOUT)
    for name in ("source", "output", "work"):
        p.add_argument(name, type=Path)
    p.add_argument("--language-build", type=Path)
    p.add_argument("--replace", action="store_true", help="replace a previous candidate after verifying the new disc")
    args = p.parse_args()
    build(
        args.edition,
        args.source,
        args.output,
        args.work,
        args.language_build
        or TOOLS.parent / "build/multilang" / ("assemble-" + args.edition),
        replace=args.replace,
    )
