"""Build Best Chinese discs with native STAGE 040 voice subtitles."""

import argparse
import json
from pathlib import Path
import struct
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[2]
BASE = 0x793000
CUES = ROOT / "config/event-subtitles/best-gainer.tsv"
# One 16-byte PS2 ADPCM block decodes to 28 samples, at 24000 Hz (verified against the Best SPU2 mix).
LENGTHS = {31: 657648, 32: 410592, 33: 129792}
CALLS = {0x1E7CC0: (0x209600, BASE), 0x1431B4: (0x1B79A0, BASE + 0x100)}


def primary_codes(ledger):
    return {
        r["character"]: int(r["code"], 16)
        for r in json.loads(ledger.read_text())["primary_assignments"]
    }


def timeline(region=""):
    path = CUES
    if region:
        path = CUES.with_name(f"best-gainer-{region}.tsv")
        ledger = ROOT / "config/zh-hant/encoding/zh-release-font-assignments.json"
        codes = primary_codes(ledger)

        def timing(p):
            return [line.split("\t")[:2] for line in p.read_text().splitlines()]

        if timing(path) != timing(CUES):
            raise ValueError(f"{region} timings differ")
    else:
        codes = primary_codes(ROOT / "config/encoding/zh-release-font-assignments.json")
    groups = {key: [] for key in LENGTHS}
    strings = []
    for i, line in enumerate(path.read_text(encoding="utf8").splitlines()):
        clip, ms, text = line.split("\t")
        group = groups[int(clip)]
        frame = round(int(ms) * 60 / 1001)
        if (
            (not group and frame != 0)
            or (group and frame <= group[-1][0])
            or not 1 <= len(text) <= 24
        ):
            raise ValueError(line)
        data = (
            bytes([0x32, 20, 0x33, 11, 0x34, 20])
            + b"".join(codes[c].to_bytes(2, "big") for c in text)
            + bytes(2)
        )
        strings.append(f"{region}s{i}: .byte " + ",".join(map(str, data)))
        group.append((frame, -10 * len(text), i))
    rows = []
    for clip, group in groups.items():
        end = round(LENGTHS[clip] * 28 / (16 * 24000) * 60000 / 1001)
        if not group or group[-1][0] >= end:
            raise ValueError(clip)
        rows.append(f"{region}c{clip}:")
        for (_, x, i), stop in zip(group, [r[0] for r in group[1:]] + [end]):
            rows.extend([f".short {stop},{x}", f".word {region}s{i}"])
        rows.append(".word 0,0")
    return "\n".join(rows + strings) + "\n"


def patches(multilang=False, *, lang_id=0x78CCBC):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        regions = ["", "tw", "hk"] if multilang else [""]
        (root / "cues.inc").write_text("\n.balign 4\n".join(map(timeline, regions)))
        source = Path(__file__).resolve().with_suffix(".S")
        for cmd in [
            [
                "as",
                "-EL",
                "-march=r5900",
                *(["--defsym", f"LANG_ID={lang_id:#x}"] if multilang else []),
                "-mgp64",
                "-mabi=eabi",
                "-o",
                "voice.o",
                str(source),
            ],
            [
                "ld",
                "-EL",
                f"-Ttext={BASE:#x}",
                "-e",
                "arm_voice",
                "-o",
                "voice.elf",
                "voice.o",
            ],
            ["objcopy", "-O", "binary", "-j", ".text", "voice.elf", "voice.bin"],
        ]:
            subprocess.run(
                ["mipsel-linux-gnu-" + cmd[0], *cmd[1:]], cwd=root, check=True
            )
        data = (root / "voice.bin").read_bytes()
    if len(data) > (0x2800 if multilang else 4096):
        raise ValueError("subtitle payload exceeds reserved page")
    result = {BASE: (bytes(len(data)), data)}
    for pc, targets in CALLS.items():
        result[pc] = tuple(struct.pack("<I", 0x0C000000 | (t >> 2)) for t in targets)
    return result


def build(source, target, multilang=False):
    from tools.srwz.iso9660 import member_map, scan_iso9660

    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    member = member_map(scan_iso9660(source))["SLPS_732.70"]
    start = member.extent_lba * 2048
    with source.open("rb") as f:
        f.seek(start)
        elf = f.read(member.size)
    ph = struct.unpack_from("<I", elf, 28)[0]
    size, count = struct.unpack_from("<HH", elf, 42)
    segments = [struct.unpack_from("<8I", elf, ph + i * size) for i in range(count)]
    edits = {}
    if multilang:
        # Bind the runtime selector to the language hook linked for this ISO.
        work = ROOT / "build/multilang/assemble-best"
        hook = (work / "hook.bin").read_bytes()
        if (
            "0078ccbc T lang" not in (work / "symbols.txt").read_text().splitlines()
            or not hook
            or hook not in elf
        ):
            raise ValueError("Best language hook mismatch")
    for pc, (before, after) in patches(multilang).items():
        [pos] = [
            o + pc - v
            for k, o, v, _, n, *_ in segments
            if k == 1 and v <= pc and pc + len(before) <= v + n
        ]
        if elf[pos : pos + len(before)] != before:
            raise ValueError(f"Best preimage mismatch at {pc:#x}")
        edits[start + pos] = after
    target.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cp", "-c", str(source), str(target)], check=True)
    with target.open("r+b") as f:
        for pos, data in edits.items():
            f.seek(pos)
            f.write(data)
            f.seek(pos)
            if f.read(len(data)) != data:
                raise IOError(f"ISO readback failed at {pos:#x}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--multilang", action="store_true")
    args = parser.parse_args()
    build(args.source, args.target, args.multilang)
