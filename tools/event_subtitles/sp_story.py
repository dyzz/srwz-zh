"""Native SP story captions for the BSW1 and BSW4 map effects."""

import csv
import json
from pathlib import Path
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).resolve().with_name("runtime.S")
CUES = ROOT / "config/event-subtitles/sp-story.tsv"
SC = ROOT / "config/encoding/zh-release-font-assignments.json"
TC = ROOT / "config/zh-hant/encoding/zh-release-font-assignments.json"
INPUTS = (SOURCE, Path(__file__).resolve(), CUES, SC, TC)
# Between gallery_save_roster's last byte (0x8bea2f) and the menu's language
# imports. The widescreen builder replaces the language segment and rebinds
# the first import to its own language selector.
BASE, LIMIT = 0x8BEA80, 0x8BF000
SITE = 0x14451C
# (effect, CCC, frame) in retail VEFF2DX. 302's stop marker has no line.
VOICES = (
    (260, 29, 10), (260, 399, 70), (260, 50, 160),
    (302, 158, 30), (302, 159, 210), (302, 160, 352), (302, 161, 570),
    (302, 30, 635), (302, 233, 725), (302, 39, 855), (302, 166, 1020),
    (302, 167, 1300),
)


def primary_codes(ledger):
    rows = json.loads(ledger.read_text(encoding="utf8"))["primary_assignments"]
    return {r["character"]: int(r["code"], 16) for r in rows}


def timeline(path=CUES):
    sc, tc = primary_codes(SC), primary_codes(TC)
    records, strings, ends = [], {}, {}
    with path.open(encoding="utf8") as f:
        rows = csv.DictReader(f, delimiter="\t")
        for i, (row, voice) in enumerate(zip(rows, VOICES, strict=True)):
            effect, ccc, start, end = (int(row[k]) for k in ("effect", "ccc", "start", "end"))
            if (effect, ccc, start) != voice or not ends.get(effect, 0) <= start < end <= 65535:
                raise ValueError(f"invalid SP subtitle timing at {voice}")
            ends[effect] = end
            records.append(f".short {effect},{start},{end},0")
            for region, codes in (("zh", sc), ("tw", tc), ("hk", tc)):
                text = row[region]
                if not 1 <= len(text) <= 24 or any(c not in codes for c in text):
                    raise ValueError(f"invalid {region} subtitle at {voice}: {text}")
                data = (bytes([0x32, 20, 0x33, 11, 0x34, 20])
                        + b"".join(codes[c].to_bytes(2, "big") for c in text) + bytes(2))
                label = strings.setdefault(data, f"{region}_{i}")
                records.append(f".word {label},{-10 * len(text)}")
    records.append(".word 0")
    records.extend(f"{label}: .byte " + ",".join(map(str, data)) for data, label in strings.items())
    return "\n".join(records) + "\n"


def patches():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "cues.inc").write_text(timeline())
        for tool, *args in [
            ("as", "-EL", "-march=r5900", "--defsym", f"LANG_IMPORT={LIMIT:#x}",
             "-mgp64", "-mabi=eabi", "-o", "story.o", str(SOURCE)),
            ("ld", "-EL", f"-Ttext={BASE:#x}", "-e", "draw", "-o", "story.elf", "story.o"),
            ("objcopy", "-O", "binary", "-j", ".text", "story.elf", "story.bin"),
        ]:
            subprocess.run(["mipsel-linux-gnu-" + tool, *args], cwd=root, check=True)
        data = (root / "story.bin").read_bytes()
    if not 0 < len(data) <= LIMIT - BASE:
        raise ValueError("SP subtitles overlap the menu")
    return {
        SITE: (struct.pack("<I", 0x0C06ECCC), struct.pack("<I", 0x0C000000 | BASE >> 2)),
        BASE: (bytes(len(data)), data),
    }
