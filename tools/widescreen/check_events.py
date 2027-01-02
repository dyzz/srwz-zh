"""Read back the map panel, captions and 16:9 event chunks of a finished multilingual ISO.

    python tools/widescreen/check_events.py sp DISC.iso build/multilang/widescreen-sp/symbols.json

The symbols must belong to the display stage of this build. The animation
tables, language overrides and backup code are read from the finished disc.
--replay also rebuilds the regional caption program, its field backup,
the separate voice/story subtitle programs and every decoded chunk using
the local drawings.
--run-panel uses Unicorn to execute the actual spirit panel hooks for both
aspect ratios, including the native clipping path in 4:3.
"""
import argparse
import csv
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from event_subtitles import apply, caption, gainer, native, sp_story  # noqa: E402
from widescreen import build, check_event_art, gallery_data as gallery  # noqa: E402
from zh_hant.assemble_dual import Disc, Elf  # noqa: E402


def require(ok, message):
    if not ok:
        raise ValueError(message)


def address(hi, lo):
    return ((hi & 65535) << 16) + ((lo & 65535) ^ 32768) - 32768


def timeline(edition, cues):
    """Each translation is centred using its own width."""
    return sorted((c["effect"], c["start_frame"], c["end_frame"],
                   -(caption.width(c["chinese_draft"], edition) // 2)) for c in cues)


def captions(elf, edition, expected):
    """Check the code actually loaded, even when the input predates a profile fix."""
    profile = native.feedback_profile(edition)
    page = native.PROFILES[edition][-1]
    # caption_backup in feedback.S. Decode its actual lui/lw, including
    # negative low halves. The address in the build profile alone proves nothing.
    hi, lo, bit = struct.unpack("<3I", elf.get(page + 0x820, 12))
    require((hi >> 16, lo >> 16, bit) == (0x3C08, 0x8D08, 0x31080001), "unknown field selection")
    native.check_frame_parity(elf.get(profile["frame_info"], 12), {"frame_parity": address(hi, lo)})
    for site, _, word in native.hooks(edition):
        require(elf.word(site) == word, f"missing caption hook at {site:#x}")

    # runtime.S loads $14 with the first 12-byte cue. Check every string,
    # including regional overrides. A font-size change can outlive an old ISO.
    high, low = struct.unpack("<2I", elf.get(page + 0x54, 8))
    require((high >> 16, low >> 16) == (0x3C0E, 0x65CE), "unknown caption cue pointer")
    first = address(high, low)
    require(page < first < page + 0x800, "caption cues outside page")
    w, h = caption.CELL[edition]
    end_table = first + 12 * len(expected)
    require(expected and end_table + 4 < page + 0x800, "invalid caption table length")
    for i, cue in enumerate(expected):
        at = first + 12 * i
        effect, start, end, x, text = struct.unpack("<3HhI", elf.get(at, 12))
        require((effect, start, end, x) == cue, f"wrong timing or centre at cue {i}")
        require(end_table + 4 <= text <= page + 0x800 - 10, f"invalid caption pointer at cue {i}")
        require(elf.get(text, 6) == bytes((50, w, 51, h, 52, w)), f"stale caption size at cue {i}")
        words = range(text + 6, min(text + 56, page + 0x800 - 1), 2)
        length = next((j for j, addr in enumerate(words) if elf.get(addr, 2) == b"\0\0"), 0)
        require(1 <= length <= 24, f"empty or unterminated caption at cue {i}")
    require(elf.word(end_table) == 0, "unexpected caption table tail")
    return len(expected)


def caption_source(edition, language):
    """Use the same section and overlay order as apply_traditional_assets."""
    root = apply.ROOT
    if language == "sc":
        return [c for c in apply.load_captions() if edition != "sp" or not c.get("edition_extra")]
    require(language in ("tw", "hk"), f"unknown caption language {language}")
    hant = root / "config/zh-hant"
    sections = json.loads((hant / "sections.json").read_text(encoding="utf-8"))
    overlays = ["overlay"] + (["overlay-hk"] if language == "hk" else [])
    cues = []
    for path in [apply.SP_CAPTIONS] + ([apply.MAIN_CAPTIONS] if edition != "sp" else []):
        rows = sections[path + "#captions"]["value"]
        for folder in overlays:
            override = hant / folder / path
            if override.is_file():
                rows = json.loads(override.read_text(encoding="utf-8"))["captions"]
        cues.extend(rows)
    return cues


def caption_page(edition, language, cues):
    """Rebuild text, drawing and field restoration with the regional codebook."""
    root = apply.ROOT
    if language == "sc":
        return native.compile_lines(root, edition, cues)
    with TemporaryDirectory() as folder:
        view = Path(folder)
        (view / "config").mkdir()
        (view / "config/encoding").symlink_to(root / "config/zh-hant/encoding", target_is_directory=True)
        (view / "vendor").symlink_to(root / "vendor", target_is_directory=True)
        return native.compile_lines(view, edition, cues)


def verify_caption_page(elf, edition, language, expected):
    address = native.PROFILES[edition][-1]
    actual = elf.get(address, len(expected))
    require(len(actual) == len(expected), f"{language}: truncated caption page")
    if actual != expected:
        offset = next(i for i, (a, b) in enumerate(zip(actual, expected)) if a != b)
        section = "caption program or text" if offset < 0x800 else "caption field backup"
        raise ValueError(f"{language}: {section} differs at {address + offset:#x}")


def extra_captions(edition, sy):
    """The Best voice cues and SP story cuts bypass the regular caption table."""
    if edition == "best":
        patches = gainer.patches(multilang=True, lang_id=sy["lang"])
    elif edition == "sp":
        patches = sp_story.patches()
    else:
        return {}
    expected = {pc: data for pc, (_, data) in patches.items()}
    if edition == "sp":
        # SP loads its language pointer indirectly from the first menu word.
        expected[sp_story.LIMIT] = struct.pack("<I", sy["lang"])
    return expected


def verify_extra_captions(elf, language, expected):
    for pc, data in expected.items():
        actual = elf.get(pc, len(data))
        require(len(actual) == len(data), f"{language}: truncated extra subtitles at {pc:#x}")
        if actual != data:
            offset = next(i for i, (a, b) in enumerate(zip(actual, data)) if a != b)
            raise ValueError(f"{language}: extra subtitles differ at {pc + offset:#x}")


def overlay(raw, patch):
    """Assemble the ELF for just one boot language, without changing the ISO."""
    elf = Elf(raw)
    if patch:
        pos = 32 + 12 * patch.rows
        for start, end in patch.writes():
            size = end - start
            elf.put(start, patch.data[pos + 8:pos + 8 + size])
            pos += 8 + size + (-size % 4)
    return elf


def run_panel(elf, sy):
    """Begin at the caller, including the delay slot, and check what comes back."""
    from unicorn import Uc, UC_ARCH_MIPS, UC_HOOK_CODE, UC_MODE_LITTLE_ENDIAN, UC_MODE_MIPS64
    from unicorn import mips_const as m

    vm = Uc(UC_ARCH_MIPS, UC_MODE_LITTLE_ENDIAN | UC_MODE_MIPS64)
    vm.mem_map(0, 0x1000000)
    obj = 0xF00000
    slide, clip = sy["PANEL_SLIDE"], sy["PANEL_CLIP"]
    for at, size in ((slide, 0x1D0), (clip, 0x4C), (sy["slide_width"], 24),
                     (sy["slide_dim"], 28), (sy["panel_clip"], 96)):
        vm.mem_write(at, elf.get(at, size))

    # Stop on the first instruction back in the caller. With only an
    # exclusive end PC Unicorn can report the preceding linear instruction.
    for pc in (slide + 0x38, slide + 0x158, slide + 0x1D0, clip + 0x4C):
        vm.hook_add(UC_HOOK_CODE, lambda machine, *_: machine.emu_stop(), begin=pc, end=pc)

    def execute(start, end):
        vm.emu_start(start, end + 4, count=80)
        require(vm.reg_read(m.UC_MIPS_REG_PC) == end, f"panel did not return from {start:#x}")

    for wide, width in ((0, 640), (1, 854)):
        vm.mem_write(sy["wide_enabled"], struct.pack("<I", wide))
        vm.mem_write(obj + 16, struct.pack("<I", 213))
        vm.reg_write(m.UC_MIPS_REG_V0, obj)
        vm.reg_write(m.UC_MIPS_REG_A1, 0)
        execute(slide + 0x30, slide + 0x38)
        require(vm.reg_read(m.UC_MIPS_REG_A1) == width and vm.reg_read(m.UC_MIPS_REG_T0) == 213,
                f"incorrect panel slide at width {width}")
        for site in (slide + 0x150, slide + 0x1C8):
            for value in (0, 48, 56, 64):
                vm.mem_write(obj + 56, bytes([value]))
                execute(site, site + 8)
                require(vm.reg_read(m.UC_MIPS_REG_A0) == min(64, value + 8),
                        f"incorrect panel dimming at {site:#x}")
        for left, right in ((-212, -128), (-106, 58), (-20, 120), (0, 639), (600, 745), (800, 933)):
            vm.reg_write(m.UC_MIPS_REG_S3, left + 1726)
            vm.reg_write(m.UC_MIPS_REG_S1, right + 1731)
            execute(clip, clip + 0x4C)
            if wide:
                expected = tuple(min(745, max(-106, v)) & 0x7FF for v in (left, right))
            else:
                # Native code clamps the exclusive right edge before subtracting one.
                expected = min(639, max(0, left)), (min(639, max(0, right + 1)) - 1) & 0x7FF
            seen = tuple(vm.reg_read(reg) & 0x7FF for reg in (m.UC_MIPS_REG_S3, m.UC_MIPS_REG_V0))
            require(seen == expected, f"panel clip at width {width}, {left}..{right}: {seen} != {expected}")


def check(edition, path, sy, replay=False, panel=False, report=None):
    disc = Disc(path)
    raw = disc.read(build.EDITIONS[edition].exe)
    key, sector, sectors = disc.vmap()["EFF/VEFF2DX.BIN"]
    alloc, read, _, _, table = build.EFFECTS[edition]
    slide = sy["PANEL_SLIDE"]
    sites = [(slide + 0x30, "slide_width", True), (sy["PANEL_CLIP"], "panel_clip", False),
             (slide + 0x150, "slide_dim", True), (slide + 0x1C8, "slide_dim", True),
             (alloc, "gallery_alloc", True), (read, "gallery_read", True)]
    common, art = {}, []
    extra = extra_captions(edition, sy) if replay else {}
    timings = None
    for language, prefix in (("sc", None), ("tw", "PATCH"), ("hk", "PATCH2")):
        patch = build.language_patch(path, sy[prefix + "_LBA"], sy[prefix + "_SECTORS"]) if prefix else None
        elf = overlay(raw, patch)
        for site, label, link in sites:
            require(elf.word(site) == build.branch(sy[label], link), f"{language}: missing {label} at {site:#x}")
        if panel:
            run_panel(elf, sy)
        source = caption_source(edition, language)
        expected_cues = timeline(edition, source)
        timing = [row[:3] for row in expected_cues]
        if timings is None:
            timings = timing
        require(timings == timing, f"{language}: different subtitle timeline")
        cues = captions(elf, edition, expected_cues)
        if replay:
            verify_caption_page(elf, edition, language, caption_page(edition, language, source))
            verify_extra_captions(elf, language, extra)
        row = patch and patch.row(key)
        lba, count = row[1:] if row else (sector, sectors)
        # A translation can change the size of an earlier effect. Its 4:3
        # offsets have to come from this language's patched executable.
        offsets = struct.unpack("<301I", elf.get(table, 301 * 4))
        cursor = sy["gallery_chunks"]
        clocks = 0
        with path.open("rb") as stream:
            def chunk(offset, size):
                require(0 < size and offset + size <= count * 2048, f"{language}: effect outside archive")
                stream.seek(lba * 2048 + offset)
                data = stream.read(size)
                require(len(data) == size, "truncated effect")
                return data

            for expected in gallery.EFFECTS:
                n, offset, size, length = struct.unpack("<4I", elf.get(cursor, 16))
                cursor += 16
                require(n == expected, f"{language}: missing wide effect {expected}")
                source = chunk(offsets[n], offsets[n + 1] - offsets[n])
                wide = chunk(offset, size)
                if language == "sc":
                    old = gallery.decode_production(source).output
                    new = gallery.decode_production(wide).output
                    frames = gallery.decode(gallery.records(old)[1])[0]
                    require(len(new) == length and gallery.decode(gallery.records(new)[1])[0] == frames,
                            f"{language}: size or clock count changed in {n}")
                    if replay:
                        plan = gallery.Effect(n, old, gallery.DRAWINGS)
                        require(plan.wide_chunk() == new, f"{language}: stale wide animation {n}")
                        packed = gallery.Effect(n, new)
                        problems = list(check_event_art.mask_edges(packed))
                        require(not problems, f"effect {n}: parked window or flash {problems[:3]}")
                        if any(key[0] == n for key in gallery.ART):
                            art.extend(check_event_art.drawings(gallery.Effect(n, old), plan, packed))
                    common[n] = source, wide, length, frames
                else:
                    require((source, wide, length) == common[n][:3], f"{language}: different effect {n}")
                clocks += common[n][3]
        require(elf.word(cursor) == 0, "unexpected gallery table tail")
        print(edition, language, cues, "cues,", len(common), "effects,", clocks, "clocks",
              f"{len(extra)} extra subtitle regions" if extra else "",
              "panel 640/854" if panel else "", flush=True)
    if report:
        with report.open("w") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(check_event_art.FIELDS)
            writer.writerows(art)
        print(edition, len(art), "event drawings,",
              sum(row[-2] + row[-1] for row in art), "reviewed seam rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("edition", choices=build.EDITIONS)
    parser.add_argument("disc", type=Path)
    parser.add_argument("symbols", type=Path)
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--run-panel", action="store_true")
    parser.add_argument("--art-csv", type=Path, help="report the actual event drawing joins (implies --replay)")
    args = parser.parse_args()
    check(args.edition, args.disc, json.loads(args.symbols.read_bytes()),
          args.replay or bool(args.art_csv), args.run_panel, args.art_csv)
