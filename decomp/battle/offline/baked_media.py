"""Read battle members for the baked wasm32 probe. Never copy the ISO.

Run in the private probe directory with SRWZ_EDITION and SRWZ_DISC set
to the edition and finished ISO. The files are indexed by the release
disc's SEG offsets, with a manifest of decoded contents. Use a separate
directory for a different build. --check compares each file with a fresh
decode of the selected disc without modifying the cache.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'docs/battle-wide-re1'))
from script_assets import BAKED, DISC, EDITION, decode_production, members, require, words

ASSETS = ("SRVC", "TWP", "TBG", "TRB", "TCI", "TBA", "TICI", "TRICMN")


def cache(folder, verify=False):
    require(EDITION in ("sp", "original", "best") and not BAKED, "use SRWZ_EDITION and SRWZ_DISC only")
    if not verify:
        folder.mkdir(parents=True, exist_ok=True)
    catalog = []
    with DISC.open("rb") as iso:
        def read(name, at=0, size=None):
            m = members()[name]
            n = m.size if size is None else size
            require(0 <= at < m.size and 0 < n <= m.size - at, f"{name} bounds")
            iso.seek(m.extent_lba * 2048 + at)
            data = iso.read(n)
            require(len(data) == n, f"{name} short read")
            return data

        def store(path, data):
            if not path.exists() or path.read_bytes() != data:
                require(not verify, f"missing or stale: {path}")
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(data)
                tmp.replace(path)
            return sha256(data).hexdigest()

        # Timing uses only the directory lengths. No playback or sound bank.
        voice = store(folder.parent / "voice.msh", read("SOUND/CCC.MSH"))
        tables = {}
        for name in ("SIBG", "SIPI", "SIRB", "SIWP"):
            file = name + ".BIN"
            tables[file] = store(folder / file, read("BTL/" + file))
        for bank, name in enumerate(ASSETS, 18 if EDITION == "sp" else 17):
            raw = read(f"BTL/{name}.SEG")
            offsets = words(raw, 0, len(raw) // 4)
            require(len(raw) == len(offsets) * 4 and offsets[0] == 0, name)
            tables[name + ".SEG"] = store(folder / (name + ".SEG"), raw)
            # The first two TRICMN members are requested as one block.
            for index, (lo, hi) in enumerate(zip(offsets, offsets[1:])):
                if name == "TRICMN":
                    if index == 1:
                        continue
                    if index == 0:
                        hi = offsets[2]
                data = read(f"BTL/{name}.BIN", lo, hi - lo)
                if name not in ("SRVC", "TRICMN"):
                    data = decode_production(data).output
                digest = store(folder / f"{bank}-{lo}.dat", data)
                catalog.append([bank, name, index, lo, hi, len(data), digest])
            print(name, len(offsets) - 1, flush=True)
    info = dict(disc=DISC.name, tables=tables, voice=voice, members=catalog)
    store(folder / "manifest.json", (json.dumps(info, indent=1) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    cache(Path("media"), parser.parse_args().check)
