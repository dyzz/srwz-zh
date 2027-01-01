"""Compile the local edition's timed map captions into the native font pass."""

import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from . import caption
from srwz.tim2 import parse_tim2
from srwz.text import load_text_table, original_fullwidth_ascii_overrides

# First of two adjacent calls, leaving the second free for Best's confession
# and SP's BSW scenes. All three executables use the same effect-slot layout.
# call site, original callee, pool, text style, native print, reserved page
PROFILES = {
    "original": (0x14319C, 0x1AA5A0, 0x59F7B0, 0x46E330, 0x13C5A0, 0x790000),
    "best": (0x14319C, 0x1AA960, 0x59FFB0, 0x46EB30, 0x13C5A0, 0x790000),
    "sp": (0x144504, 0x1AE330, 0x629BB0, 0x4ED5B0, 0x13D050, 0x825800),
}
SOURCE = Path(__file__).with_name("runtime.S")
MARKER = b"SRWZTXT1"
LEDGER = "config/encoding/zh-release-font-assignments.json"


def hook(edition):
    site, original, *_, page = PROFILES[edition]
    return site, 0x0C000000 | original >> 2, 0x0C000000 | page >> 2


FEEDBACK = SOURCE.with_name("feedback.S")
SP_FEEDBACK = dict(frame_info=0x16DE40, frame_parity=0x457CF0, wait_gif=0x16B558,
                   poll=0x141810, flush_cache=0x11B260, screen_effect_enabled=0x4CB080,
                   feedback_hook=0x144B00, final_draw_hook=0x144B30)


def feedback_profile(edition):
    if edition == "sp":
        return SP_FEEDBACK
    return json.loads((SOURCE.parents[2] / f"config/event-subtitles/{edition}.json").read_text())


def hooks(edition):
    profile = feedback_profile(edition)
    base = PROFILES[edition][-1] + 0x800
    site, flush = (0x144640, 0x13B740) if edition == "sp" else (0x1432D8, 0x13ACA0)
    yield hook(edition)
    for pc, old, offset in [(site, flush, 0), (profile["feedback_hook"], profile["frame_info"], 0x400),
                            (profile["final_draw_hook"], profile["poll"], 0x100)]:
        yield pc, 0x0C000000 | old >> 2, 0x0C000000 | (base + offset) >> 2


def check_frame_parity(function, profile):
    """FRAME_INFO returns the address of the field word; the backup must read the same one."""
    lui, jr, addiu = struct.unpack("<3I", function)
    low = (addiu & 0xFFFF ^ 0x8000) - 0x8000
    if (lui >> 16, jr, addiu >> 16) != (0x3C02, 0x03E00008, 0x2442) or (lui << 16 & 0xFFFFFFFF) + low != profile["frame_parity"]:
        raise ValueError("frame_parity is not the word FRAME_INFO returns")


def check_feedback_space(records):
    end = 0x2FC0
    for idx, divisor in ((2, 512), (3, 256)):
        pictures = parse_tim2(records[idx]).pictures
        end += min(8, (pictures[0].clut_color_count + 255) // 256) * 4
        end += sum(p.width * p.height // divisor for p in pictures if p.image_size)
    if end > 0x3D00:
        raise ValueError("effect 257 overlaps the clean field buffers")


def encode_lines(root, captions, edition):
    ledger = json.loads((root / LEDGER).read_text())
    codes = {r["character"]: int(r["code"], 16) for r in ledger["primary_assignments"]}
    table = load_text_table(root / "vendor/upstream-python/project/tbl_all.json")
    codes.update(original_fullwidth_ascii_overrides(table))
    codes.update({" ": 0x8140, "!": codes["！"]})
    rows, strings, ends = [], [], {}
    for n, cue in enumerate(sorted(captions, key=lambda c: (c["effect"], c["start_frame"]))):
        effect, start, end = (cue[k] for k in ("effect", "start_frame", "end_frame"))
        text = cue["chinese_draft"]
        if not (255 <= effect <= 282 and effect != 260 and ends.get(effect, 0) <= start < end <= 65535):
            raise ValueError(f"invalid event subtitle timing: {effect} {start}..{end}")
        ends[effect] = end
        if not 1 <= len(text) <= 24 or any(c not in codes for c in text):
            raise ValueError(f"invalid event subtitle text: {text}")
        data, x = caption.line(text, codes, edition)
        rows.extend([f".short {effect},{start},{end},{x}", f".word line_{n}"])
        strings.append(f"line_{n}: .byte " + ",".join(map(str, data)))
    if not rows:
        raise ValueError("empty event subtitle timeline")
    return "\n".join(rows + [".word 0"] + strings) + "\n"


def compile_lines(root, edition, captions):
    _, original, pool, style, draw, page = PROFILES[edition]
    defs = dict(ORIGINAL=original, POOL=pool, STYLE=style, PRINT=draw)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path / "cues.inc").write_text(encode_lines(root, captions, edition))
        flags = [arg for k, v in defs.items() for arg in ("--defsym", f"{k}={v:#x}")]
        for tool, *args in [
            ("as", "-EL", "-march=r5900", "-mgp64", "-mabi=eabi", *flags, "-o", "native.o", str(SOURCE.resolve())),
            ("ld", "-EL", f"-Ttext={page:#x}", "-e", "draw", "-o", "native.elf", "native.o"),
            ("objcopy", "-O", "binary", "-j", ".text", "native.elf", "native.bin"),
        ]:
            subprocess.run(["mipsel-linux-gnu-" + tool, *args], cwd=path, check=True)
        code = (path / "native.bin").read_bytes()
        profile = feedback_profile(edition)
        defs = {k.upper(): profile[k] for k in
                ("frame_info", "frame_parity", "wait_gif", "flush_cache", "screen_effect_enabled")}
        defs.update(EFFECT_POOL=pool, PAYLOAD_BASE=page & ~0xFFFF, NATIVE_POLL=profile["poll"],
                    PACKET_BASE=0x82F000 if edition == "sp" else 0x798000,
                    FLUSH_TEXT=0x13B740 if edition == "sp" else 0x13ACA0)
        flags = [arg for k, v in defs.items() for arg in ("--defsym", f"{k}={v:#x}")]
        for tool, *args in [
            ("as", "-EL", "-mips3", *flags, "-o", "fb.o", str(FEEDBACK.resolve())),
            ("ld", "-EL", f"-Ttext={page + 0x800:#x}", "-e", "caption_backup", "-o", "fb.elf", "fb.o"),
            ("objcopy", "-O", "binary", "-j", ".text", "fb.elf", "fb.bin"),
        ]:
            subprocess.run(["mipsel-linux-gnu-" + tool, *args], cwd=path, check=True)
        feedback = (path / "fb.bin").read_bytes()
    if not 0 < len(code) <= 0x800 or not 0 < len(feedback) <= 0x800:
        raise ValueError("native caption page overflow")
    return code.ljust(0x800, b"\0") + feedback


def install(payload, root, edition, captions):
    code = compile_lines(root, edition, captions)
    # The main discs reserve +0x6000 for battle SELECT. Use the old overlay
    # program page there. SP has its own free page before the gallery scripts.
    start = PROFILES[edition][-1] & 0xFFFF
    if any(payload[start:start + 0x1000]) or any(payload[0x1C2C:0x1C34]):
        raise ValueError("native caption region occupied")
    payload[0x1C2C:0x1C34] = MARKER
    payload[start:start + len(code)] = code
    return {"offset": start, "size": len(code), "sha256": hashlib.sha256(code).hexdigest(),
            "codebook": hashlib.sha256((root / LEDGER).read_bytes()).hexdigest()}


def verify(elf, offset, proof):
    size = proof["size"]
    start = offset + proof["offset"]
    code = elf[start:start + size]
    if (elf[offset + 0x1C2C:offset + 0x1C34] != MARKER or not 0 < size <= 0x1000
            or hashlib.sha256(code).hexdigest() != proof["sha256"]):
        raise AssertionError("native event subtitle readback drift")
