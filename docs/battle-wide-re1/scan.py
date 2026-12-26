"""Cross-reference every mapped nonempty TWP against the decompiled viewer list builder."""

import collections
import csv
import ctypes as ct
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path

from replay import ROOT, F, G


def main(lib, ram):
    ee = (ct.c_void_p * 3)(ct.cast(ct.c_char_p(ram), ct.c_void_p), None, None)
    mapping = (F / "siwp.bin").read_bytes()
    index = collections.defaultdict(list)
    assert len(mapping) == 853 * 21 * 8
    for u in range(853):
        slots = (ct.c_int16 * 21)()
        valid = slots[: lib.weapon_slots(ee, u, slots)]
        for s in range(21):
            n = struct.unpack_from("<H", mapping, 8 * (21 * u + s))[0]
            if n == 0 or n >= 1263:
                continue
            record = struct.unpack_from("<H", ram, 0x791E00 + 42 * u + 2 * s)[0]
            flags = lib.attack_flags(ee, u, s) if record else 0
            p = lib.combo_entry(ee, u, s, 0) if flags & 8 else 0
            pilot = struct.unpack_from("<h", ram, p + 6)[0] if p else None
            index[n].append((u, s, record, flags, pilot, s in valid))
    with (ROOT / "docs/battle-wide-sp-v21/weapons.csv").open(
        encoding="utf-8-sig"
    ) as fp:
        ids = [
            int(r["TWP"][3:])
            for r in csv.DictReader(fp)
            if r["状态"] not in ("空块", "无武器映射")
        ]
    stats = collections.Counter()
    with open("selection.csv", "w", newline="") as fp:
        w = csv.writer(fp, lineterminator="\n")
        w.writerow(
            [
                "TWP",
                "siWpPairs",
                "listedPairs",
                "firstListedUnit",
                "slot",
                "record",
                "attackFlags",
                "comboPilot",
                "filter",
            ]
        )
        for n in ids:
            candidates = index[n]
            listed = [row for row in candidates if row[-1]]
            reason = (
                "listed"
                if listed
                else "noRecord"
                if not any(r[2] for r in candidates)
                else "filtered"
            )
            stats[reason] += 1
            if listed and listed[0][:2] != candidates[0][:2]:
                stats["alternate"] += 1
            if any(r[3] & 4 for r in listed):
                stats["tri"] += 1
            if any(r[3] & 8 for r in listed):
                stats["combo"] += 1
            w.writerow(
                [
                    n,
                    len(candidates),
                    len(listed),
                    *(listed[0][:5] if listed else [""] * 5),
                    reason,
                ]
            )
    print(stats)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        so = Path(tmp) / "re1.so"
        subprocess.run(
            [
                "cc",
                "-std=c11",
                "-shared",
                "-fPIC",
                *(ROOT / "decomp/sp/re1").glob("*.c"),
                "-o",
                so,
            ],
            check=True,
        )
        main(
            ct.CDLL(str(so)), zipfile.ZipFile(G / "boot/menu.p2s").read("eeMemory.bin")
        )
