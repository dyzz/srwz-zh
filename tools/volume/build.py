"""Give a widescreen disc separate volumes for voice, sound effects and music, in the game's system settings.

Runs after widescreen/battle.py, whose segment it extends by volume.S, and before the music player, which starts
where that ends. The levels are saved in LANG.BIN by the title panel's code; its symbols come from the work
folder of widescreen/build.py. The receipt goes on from battle.py's, which lies beside the input.

usage: build.py EDITION INPUT.iso OUTPUT.iso WIDESCREEN_WORK [--replace]     (EDITION: original, best, sp)
"""
import argparse
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
sys.path[:0] = [str(TOOLS)]
from build_builtin_cheats import symbols  # noqa: E402
from special_disc.iso_relocation import append_members, verify_relocation, verify_untouched  # noqa: E402
from widescreen.disc import HEAPS, LanguagePatch, check_clear, heap_words  # noqa: E402
from zh_hant import assemble_dual as dual  # noqa: E402

TAG = b"SRWZAR01"  # widescreen/build.py's segment
HEAP_UNIT = 4096   # vocal_bgm/build_image.py expects the heap whole units after the panels
SECTOR = 2048

# What the code calls or returns to, the tables of the settings panel, TABS, the intermission's current tab, and
# VOICES, the character library's table of voice lines.
GAME = {
    "original": dict(
        SEQ_RPC=0x18AC10, VOICE_START=0x187E80, CHANNEL_START=0x181830, CHANNEL_STOP=0x1819A0, CHANNEL_PENDING=0x181A20,
        PLAY_EFFECT=0x396D70, TEXT_WIDTH=0x139B00, TEXT_DRAW=0x13C5A0, TEXT_COLOUR=0x3AA530, TEXT_RGB=0x139A60,
        TEXT_SLANT=0x139A50, KVP_DRAW=0x36B330, FRAME_DRAW=0x36B4C0, BOX_OPEN=0x359400, BOX_TEXT=0x359B20,
        APPLY_SETTINGS=0x395EB0, KEYS=0x396848, KEYS_RETURN=0x396A30,
        ROWS=0x42E720, LIST0=0x42E700, LIST1=0x42E710, CHANGED=0x443F10, TABS=0x6D65F0, VOICES=0x4183CC),
    "best": dict(
        SEQ_RPC=0x18AFB0, VOICE_START=0x188220, CHANNEL_START=0x181BD0, CHANNEL_STOP=0x181D40, CHANNEL_PENDING=0x181DC0,
        PLAY_EFFECT=0x397370, TEXT_WIDTH=0x139B00, TEXT_DRAW=0x13C5A0, TEXT_COLOUR=0x3AAD00, TEXT_RGB=0x139A60,
        TEXT_SLANT=0x139A50, KVP_DRAW=0x36B930, FRAME_DRAW=0x36BAC0, BOX_OPEN=0x359A00, BOX_TEXT=0x35A120,
        APPLY_SETTINGS=0x3964B0, KEYS=0x396E48, KEYS_RETURN=0x397030,
        ROWS=0x42EF50, LIST0=0x42EF30, LIST1=0x42EF40, CHANGED=0x444700, TABS=0x6D6DF0, VOICES=0x418B4C),
    "sp": dict(
        SEQ_RPC=0x18C8A0, VOICE_START=0x189B00, CHANNEL_START=0x1834B0, CHANNEL_STOP=0x183620, CHANNEL_PENDING=0x1836A0,
        PLAY_EFFECT=0x3C1520, TEXT_WIDTH=0x13A5A0, TEXT_DRAW=0x13D050, TEXT_COLOUR=0x3D5A00, TEXT_RGB=0x13A4D0,
        TEXT_SLANT=0x13A4C0, KVP_DRAW=0x390BE0, FRAME_DRAW=0x390D70, BOX_OPEN=0x37EB90, BOX_TEXT=0x37F350,
        APPLY_SETTINGS=0x3C0660, KEYS=0x3C0FF8, KEYS_RETURN=0x3C11E0,
        ROWS=0x49D340, LIST0=0x49D320, LIST1=0x49D330, CHANGED=0x4C0780, TABS=0x7632F0, VOICES=0x473B2C,
        PAGE_ICON=55, LISTEN_ICON=49, MIN_X=212),       # other sprite numbers, and wider letters
}
# Calls that now come to volume.S: {its label: (the function they called, where in each edition)}.
EDITIONS = ("original", "best", "sp")
SITES = {
    "volume_music": ("SEQ_RPC", (0x189AD0, 0x18A084, 0x18A1B4, 0x18A240, 0x18A2CC),
                     (0x189E70, 0x18A424, 0x18A554, 0x18A5E0, 0x18A66C), (0x18B740, 0x18BCF4, 0x18BE24, 0x18BEB0, 0x18BF3C)),
    "volume_song": ("SEQ_RPC", (0x189AE0, 0x18A09C), (0x189E80, 0x18A43C), (0x18B750, 0x18BD0C)),
    "volume_effects": ("SEQ_RPC", (0x18943C, 0x18A5E0, 0x18A610, 0x18A85C),
                       (0x1897DC, 0x18A980, 0x18A9B0, 0x18ABFC), (0x18B0AC, 0x18C268, 0x18C298, 0x18C4EC)),
    "volume_voice": ("VOICE_START", (0x181B34, 0x181D38), (0x181ED4, 0x1820D8), (0x1837F4, 0x1839F8)),
    "choice": ("TEXT_DRAW", (0x396658,), (0x396C58,), (0x3C0E08,)),
    "help_width": ("TEXT_WIDTH", (0x396724,), (0x396D24,), (0x3C0ED4,)),
    "header_icon": ("KVP_DRAW", (0x396310,), (0x396910,), (0x3C0AC0,)),
    "header_text": ("TEXT_DRAW", (0x396380,), (0x396980,), (0x3C0B30,)),
    "tab_frame": ("FRAME_DRAW", (0x3D90DC,), (0x3D98BC,), (0x406C3C,)),
    "tab_text": ("TEXT_DRAW", (0x3D9140,), (0x3D9920,), (0x406CA0,)),
}
CALLS = {edition: {label: (function, sites[i]) for label, (function, *sites) in SITES.items()}
         for i, edition in enumerate(EDITIONS)}
# Jumps over two instructions: {label: (where, the instructions)}.
JUMPS = {edition: {
    "row_current": (current, (0x80850018, 0x3C020000 | (GAME[edition]["ROWS"] + 0x8000) >> 16)),
    "row_at": (current + 0x30, (0x8C830008, 0x00052E3C)),
    "keys": (GAME[edition]["KEYS"], (0x96030152, 0x30621000)),
} for edition, current in zip(EDITIONS, (0x396BA0, 0x3971A0, 0x3C1350))}
# The command of each SEQ_RPC call, set in the delay slot (or the last instruction before the call).
COMMANDS = {"volume_music": 0xB0, "volume_song": 0x40, "volume_effects": 0xB1}
MUTE = 0x0002280B  # movn a1,zero,v0
# Where the panel takes the intermission's row list from: lui v1 and addiu v1,v1.
LIST_LOAD = {"original": (0x395C50, 0x395C58), "best": (0x396250, 0x396258), "sp": (0x3C0400, 0x3C0408)}
# In write_setting: sw t1,8(t0); nor t1,t1,zero; sw t1,12(t0).
MERGE_SITE = struct.pack("<3I", 0xAD090008, 0x01204827, 0xAD09000C)

LAYOUT = dict(
    MIN_X=220, MAX_X=457,                               # the gauge's ends, from the row's label
    LISTEN_ICON=51, LISTEN_ICON_X=109, LISTEN_X=129, BRACKET_X=179,
    PAGE_ICON=57, PAGE_ICON_X=-94, PAGE_ICON_Y=3,       # L1/R1, from the D-pad icon's place
    PAGE_TEXT_X=-78, HEADER_SHIFT=12,
    LIST0_COUNT=11, LIST_END=12,
    TAB_SHIFT=24,                                       # the intermission's panel grows from 108 to 132
)
TEXT = {
    "sc": {"label": ("・语音音量（", "・音效音量", "・ＢＧＭ音量"),
           "help": ("＜调整角色语音的音量。＞", "＜调整音效的音量。＞", "＜调整ＢＧＭ的音量。＞"),
           "page": "：翻页", "listen": "：试听", "failed": "音量已更改，但未能保存到记忆卡。"},
    "tc": {"label": ("・語音音量（", "・音效音量", "・ＢＧＭ音量"),
           "help": ("＜調整角色語音的音量。＞", "＜調整音效的音量。＞", "＜調整ＢＧＭ的音量。＞"),
           "page": "：翻頁", "listen": "：試聽", "failed": "音量已更改，但未能儲存到記憶卡。"},
}
HELP_STYLE = bytes.fromhex("3212330c3412")  # width, height and spacing, as in the game's help lines
BULLET = "8FD5"  # the game's rows begin with the codebook's second code for ・
BOOKS = {"sc": "encoding", "tc": "zh-hant/encoding"}


def jump(target, link=False):
    return (0x0C000000 if link else 0x08000000) | target >> 2


def text_lines():
    lines = []
    for language, texts in TEXT.items():
        codes = dual.codebook_codes(TOOLS.parent / "config" / BOOKS[language] / "zh-release-font-assignments.json")
        for name, value in texts.items():
            for suffix, text in [("", value)] if isinstance(value, str) else [(f"_{i}", t) for i, t in enumerate(value)]:
                raw = b"".join(bytes.fromhex(codes[c]) if c in codes else c.encode("cp932") for c in text)
                if name == "label":
                    raw = bytes.fromhex(BULLET) + raw[2:]
                elif name == "help":
                    raw = HELP_STYLE + raw
                lines.append(f"{name}_{language}{suffix}: .byte " + ",".join(map(str, raw + b"\0")))
    for name, text in {"text_min": "ＭＩＮ", "text_max": "ＭＡＸ", "bracket": "）"}.items():      # the same in both
        lines.append(f"{name}: .byte " + ",".join(map(str, text.encode("cp932") + b"\0")))
    return "\n".join(lines) + "\n"


def language_program(elf, folder, known):
    """Symbols of the title panel's program, which has to be the one on the disc; `known` are words changed since."""
    sy = symbols(subprocess.check_output(["mipsel-linux-gnu-nm", str(folder / "wide.elf")], text=True))
    code, start = (folder / "wide.bin").read_bytes(), sy["lang_hook"]
    if len(code) % 4 or any(elf.get(start + at, 4) != code[at:at + 4] and start + at not in known
                            for at in range(0, len(code), 4)):
        raise ValueError("the widescreen work folder belongs to another disc")
    return sy


def sample_voices(elf, disc, table):
    """[(line, line)] for each character of the library that can be heard.

    The library has a list for every work, in the order of the works: {character, line, line} up to -1."""
    half = lambda at: struct.unpack("<H", elf.get(at, 2))[0]  # noqa: E731
    pairs, lists = {}, []
    while 0x400000 < (at := elf.word(table + 4 + 4 * len(lists))) < table:
        lists.append(at)
        while half(at) != 0xFFFF:
            pairs[half(at + 2), half(at + 4)] = None    # the same character in another form has the same lines
            at += 6
    if len(lists) != 33:
        raise ValueError("unexpected voices in the character library")
    directory, archive = disc.read("SOUND/CCC.MSH"), disc.m["SOUND/CCC.MSB"]
    count = struct.unpack_from("<I", directory, 8)[0]

    def heard(voice):
        size, offset = struct.unpack_from("<2I", directory, 12 + 8 * voice)
        if voice >= count or not size or offset + size > archive.size:
            raise ValueError(f"no voice line {voice}")
        with disc.path.open("rb") as file:
            file.seek(archive.extent_lba * SECTOR + offset)
            clip = file.read(size)
        return any(any(clip[at + 2:at + 16]) for at in range(0, size, 16))      # two bytes of parameters a block
    voices = []
    for pair in pairs:
        lines = [voice for voice in pair if heard(voice)]
        if lines:
            voices.append((lines[0], lines[-1]))
    return voices


def link(edition, base, program, rows, voices, folder):
    """(code, symbols) for `base`."""
    def halves(name, address):
        return {name + "_HI": (address + 0x8000) >> 16, name + "_LO": (address & 0xFFFF ^ 0x8000) - 0x8000}
    game = dict(GAME[edition])
    defs = {**LAYOUT, **game, "SAMPLES": len(voices), **halves("LANG", program["lang"]), **halves("CHANGED", game["CHANGED"]),
            **halves("LIST0", game["LIST0"]), **halves("TABS", game["TABS"]),
            **{name: program[name] for name in ("lang_hook", "setting", "panel", "pending", "disp", "wide_enabled",
                                                "card_format_status", "write_setting")}}
    (folder / "volume.inc").write_text("".join(f".equ {k}, {v}\n" for k, v in defs.items()))
    (folder / "intermission.inc").write_text(".byte " + ",".join(map(str, rows)) + "\n")
    (folder / "voices.inc").write_text("".join(f".half {a}, {b}\n" for a, b in voices))
    (folder / "text.inc").write_text(text_lines())

    def tool(name, *args):
        return subprocess.check_output(["mipsel-linux-gnu-" + name, *map(str, args)], text=True)
    tool("as", "-EL", "-mips3", "-mabi=o64", "--fatal-warnings", "-I", folder, "-o", folder / "volume.o",
         HERE / "volume.S")
    tool("ld", "-EL", f"-Ttext={base:#x}", "-e", hex(base), "-o", folder / "volume.elf", folder / "volume.o")
    tool("objcopy", "-O", "binary", "-j", ".text", folder / "volume.elf", folder / "volume.bin")
    code = (folder / "volume.bin").read_bytes()
    return code + bytes(-len(code) % 16), symbols(tool("nm", folder / "volume.elf"))


def install(edition, disc, work, known):
    """(new executable, {address: word written}, code address, code)."""
    data = disc.read(dual.EDITIONS[edition].exe)
    elf, heap, game = dual.Elf(data), HEAPS[edition], GAME[edition]
    base = elf.word(heap.end) - heap.spare
    if any(elf.word(address) != word for address, word in heap_words(heap, base).items()):
        raise ValueError("unexpected heap boundary")
    count, table = struct.unpack_from("<H", data, 44)[0], struct.unpack_from("<I", data, 28)[0]
    (header, offset, size, reserve), = [
        (at, h[1], h[4], h[5]) for at in range(table, table + 32 * count, 32)
        for h in [struct.unpack_from("<8I", data, at)] if h[0] == 1 and h[2] == heap.segment]
    if (elf.get(heap.segment, 8) != TAG or size != reserve or offset + size != len(data)
            or not heap.segment + size <= base or base % 16):
        raise ValueError("no widescreen segment at the end of the executable")
    program = language_program(elf, work, known)

    lists = [elf.get(game[name], 13).split(bytes([LAYOUT["LIST_END"]]))[0] for name in ("LIST0", "LIST1")]
    if len(lists[0]) != LAYOUT["LIST0_COUNT"] or len(lists[1]) != 6 or max(lists[0] + lists[1]) >= 0x80:
        raise ValueError("unexpected rows in the settings panel")
    with tempfile.TemporaryDirectory() as folder:
        code, sy = link(edition, base, program, lists[1], sample_voices(elf, disc, game["VOICES"]), Path(folder))
    writes = {}

    def write(address, old, new):
        if elf.word(address) != old:
            raise ValueError(f"unexpected instruction at {address:#x}")
        writes[address] = new
    for label, (function, sites) in CALLS[edition].items():
        if label == "volume_music" and edition == "sp":
            # The battle viewer's "no BGM" (special_disc/no_bgm) has these calls already: a function that puts 0
            # for the volume while it is on and jumps to SEQ_RPC. That jump comes here instead.
            mute, = {(elf.word(site) & 0x3FFFFFF) << 2 for site in sites}
            if [elf.word(site) for site in sites] != [jump(mute, True)] * len(sites) or elf.word(mute + 8) != MUTE:
                raise ValueError("unexpected no-BGM code")
            write(mute + 12, jump(game[function]), jump(sy[label]))
            continue
        for site in sites:
            write(site, jump(game[function], True), jump(sy[label], True))
            command = COMMANDS.get(label)
            if command and 0x24040000 | command not in [elf.word(site + at) for at in (4, -4, -8)]:
                raise ValueError(f"unexpected sound command at {site:#x}")  # li a0,command
    for label, (site, old) in JUMPS[edition].items():
        write(site, old[0], jump(sy[label]))
        write(site + 4, old[1], 0)
    upper, lower = LIST_LOAD[edition]
    rows = sy["intermission_list"]
    write(upper, 0x3C030000 | (game["LIST1"] + 0x8000) >> 16, 0x3C030000 | (rows + 0x8000) >> 16)
    write(lower, 0x24630000 | game["LIST1"] & 0xFFFF, 0x24630000 | rows & 0xFFFF)
    write(dual.EDITIONS[edition].boot_site[0], jump(program["lang_hook"], True), jump(sy["boot"], True))
    writer = elf.get(program["write_setting"], program["write_file"] - program["write_setting"])
    if writer.count(MERGE_SITE) != 1:
        raise ValueError("unexpected settings writer")
    site = program["write_setting"] + writer.index(MERGE_SITE)
    writes |= {site: jump(sy["merge"], True), site + 4: 0x01204827}
    end = base + -(-len(code) // HEAP_UNIT) * HEAP_UNIT
    writes |= heap_words(heap, end)
    for address, word in writes.items():
        elf.putw(address, word)
    elf.b += bytes(base - heap.segment - size) + code
    struct.pack_into("<2I", elf.b, header + 16, *[base - heap.segment + len(code)] * 2)
    return bytes(elf.b), writes, base, code


def verify(elf, volume):
    """Check a disc's executable (assemble_dual.Elf) against the receipt's part."""
    if hashlib.sha256(elf.get(volume["address"], volume["size"])).hexdigest() != volume["sha256"]:
        raise ValueError("volume code differs")


def build(edition, source, output, work, *, replace=False):
    if source.resolve() == output.resolve():
        raise ValueError("output aliases the input disc")
    if output.exists() and not replace:
        raise FileExistsError(output)
    exe = dual.EDITIONS[edition].exe
    disc = dual.Disc(source)
    wide = json.loads(source.with_suffix(".receipt.json").read_text())
    if wide["edition"] != edition or wide["output"] != dual.disc_identity(source) or "battle" not in wide:
        raise ValueError("the receipt beside the input is not that of a disc with the 16:9 battles")
    executable, writes, base, code = install(edition, disc, work, {int(a, 16) for a in wide["elf_words"]})
    dummy, data = disc.m["DMY/DMY.BIN"], disc.read("DMY/DMY.BIN")
    patches = [LanguagePatch(dummy.extent_lba + at // SECTOR, data[at:at + 0x100000])
               for at in range(0, len(data), SECTOR) if data[at:at + 8] == b"ZHTP\1\0\0\0"]
    check_clear(patches, [(base, base + len(code)), *((a, a + 4) for a in writes)])
    members = {exe: executable}
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        staged = Path(folder) / "image.iso"
        subprocess.run(["cp", "-c", source, staged], check=True)
        proof = append_members(staged, disc.m, members, catalog_policy="inherit",
                               allowed_udf=None if edition == "sp" else {exe, "EFF/VEFF2DX.BIN"})
        verify_relocation(staged, disc.m, members, proof)
        verify_untouched(source, staged, proof["touched_spans"])
        elf = dual.Elf(dual.Disc(staged).read(exe))
        volume = {"input": wide["output"], "address": base, "size": len(code), "sha256": hashlib.sha256(code).hexdigest()}
        verify(elf, volume)
        words = [*wide["elf_words"], *(hex(a) for a in sorted(writes) if hex(a) not in wide["elf_words"])]
        report = wide | {"output": dual.disc_identity(staged),
                         "elf_words": {a: elf.word(int(a, 16)) for a in words}, "volume": volume}
        receipt = Path(folder) / "verified.json"
        receipt.write_text(json.dumps(report, indent=2) + "\n")
        dual.publish(staged, output, receipt, output.with_suffix(".receipt.json"))
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("edition", choices=GAME)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    build(args.edition, args.source, args.output, args.work, replace=args.replace)
