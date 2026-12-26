"""Independently read PS2 ELF32 load addresses, GNU symbols and both battle links.

No emulator, staging directory, generated linker script, reference dump of running
memory or MATCH flags. The compiler/source manifest is authenticated separately.
"""

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

DOC = Path(__file__).resolve().parent
ROOT = DOC.parents[1]
DISCS = {
    "original": ("original.iso", "SLPS_258.87"),
    "best": ("best.iso", "SLPS_732.70"),
    "sp": ("Super Robot Taisen Z - Special Disc [J].iso", "SLPS_259.20"),
}


def require(ok, what):
    if not ok:
        raise ValueError(what)


class Elf:
    def __init__(self, data):
        self.data = data
        require(
            len(data) >= 52 and data[:7] == b"\x7fELF\x01\x01\x01",
            "ELF32 little endian",
        )
        fmt, cpu, version, _, ph, sh, _, head, ps, pn, ss, sn, _ = struct.unpack_from(
            "<HH5I6H", data, 16
        )
        require((fmt, cpu, version, head, ps) == (2, 8, 1, 52, 32), "MIPS executable")
        require(pn and ph + pn * ps <= len(data), "program header extent")
        require(
            not sn or (ss == 40 and sh + sn * ss <= len(data)), "section header extent"
        )
        self.segments = []
        for i in range(pn):
            kind, off, va, _, size, mem, _, _ = struct.unpack_from(
                "<8I", data, ph + i * ps
            )
            if kind == 1:
                require(size <= mem and off + size <= len(data), "PT_LOAD extent")
                self.segments.append((va, va + size, off))
        self.sections = [
            struct.unpack_from("<10I", data, sh + i * ss) for i in range(sn)
        ]

    def offset(self, va, size):
        hits = [p + va - a for a, b, p in self.segments if a <= va and va + size <= b]
        require(
            size > 0 and len(hits) == 1, f"no unique file-backed PT_LOAD at {va:#x}"
        )
        return hits[0]

    def read(self, va, size):
        p = self.offset(va, size)
        return self.data[p : p + size]

    def spans(self):
        """Only the GNU link defines the covered ranges. Skip inter-section holes."""
        syms = [s for s in self.sections if s[1] == 2]
        require(len(syms) == 1 and syms[0][9] == 16, "SHT_SYMTAB")

        def section(s):
            off, n = s[4:6]
            require(off + n <= len(self.data), "short section")
            return self.data[off : off + n]

        names = section(self.sections[syms[0][6]])
        symbols = {}
        for name, addr, n, info, _, sh in struct.iter_unpack(
            "<IIIBBH", section(syms[0])
        ):
            t = info & 15
            if t not in (1, 2) or sh == 0xFFF1:
                continue
            require(0 < sh < len(self.sections) and n and addr not in symbols, "symbol")
            text = names[name : names.index(0, name)].decode()
            # The non-loaded local label @499 becomes @491 in b52. Its
            # address, type, size, payload and each complete ELF stay pinned.
            if info == 1 and text.startswith("@") and text[1:].isdigit():
                text = f"local_table_{addr:x}"
            symbols[addr] = (text, n, t, sh)
        parts = []
        for i, s in enumerate(self.sections):
            if not s[2] & 2 or not s[5]:
                continue
            start, off, n = s[3:6]
            require(
                s[1] == 1 and self.offset(start, n) == off,
                "section/load offset disagreement",
            )
            executable = bool(s[2] & 4)
            pos = start
            for addr in sorted(a for a, r in symbols.items() if r[3] == i):
                name, size, t, _ = symbols.pop(addr)
                require(
                    pos <= addr < addr + size <= start + n, f"bad symbol extent {name}"
                )
                require((t == 2) == executable, f"symbol type {name}")
                if addr > pos:
                    require(
                        executable and addr == (pos + 15) & ~15,
                        f"unexpected hole at {pos:#x}",
                    )
                    parts.append((pos, addr - pos, "padding", ""))
                parts.append((addr, size, "code" if executable else "data", name))
                pos = addr + size
            if pos != start + n:
                require(
                    executable and start + n == (pos + 15) & ~15,
                    f"section tail at {pos:#x}",
                )
                parts.append((pos, start + n - pos, "padding", ""))
        require(not symbols, "orphan symbols")
        parts.sort()
        require(
            all(a[0] + a[1] <= b[0] for a, b in zip(parts, parts[1:])),
            "overlapping sections",
        )
        return parts


def compare(reference, other, spans):
    for addr, n, kind, name in spans:
        a, b = reference.read(addr, n), other.read(addr, n)
        if a != b:
            off = next(i for i, (x, y) in enumerate(zip(a, b)) if x != y)
            raise ValueError(
                f"{kind} {name} at {addr + off:#x}: {a[off]:02x} != {b[off]:02x}"
            )


def sites(key, original, spans):
    with (DOC / "wide-sites.csv").open() as f:
        rows = [r for r in csv.DictReader(f) if r["edition"] == key]
    funcs = {name: (a, n) for a, n, t, name in spans if t == "code"}
    require(len({r["site"] for r in rows}) == len(rows) == 12, "site count")
    for r in rows:
        pc = int(r["pc"], 0)
        expected = struct.pack("<II", int(r["first"], 0), int(r["second"], 0))
        require(original.read(pc, 8) == expected, f"site pair at {pc:#x}")
        host = r["owner"]
        if host:
            a, n = funcs[host]
            require(
                pc == a + int(r["offset"], 0) and a <= pc <= a + n - 8,
                f"owner at {pc:#x}",
            )
        else:
            require(
                r["site"] in ("hud_submit", "display_output")
                and all(a + n <= pc or pc + 8 <= a for a, n, _, _ in spans),
                "external site",
            )
    require(sum(bool(r["owner"]) for r in rows) == 10, "battle sites")
    return {r["site"]: int(r["pc"], 0) for r in rows}


def controls(reference, other, spans, actor):
    """Corrupt private memory only. Each change must fail at exactly that address."""

    def first(kind):
        return next(a for a, _, t, _ in spans if t == kind)

    damaged = Elf(bytearray(other.data))
    for addr in (actor, actor + 4, first("padding"), first("data")):
        p = damaged.offset(addr, 1)
        damaged.data[p] ^= 1
        try:
            compare(reference, damaged, spans)
        except ValueError as exc:
            require(f" at {addr:#x}:" in str(exc), "wrong first difference")
        else:
            raise ValueError(f"undetected mutation at {addr:#x}")
        damaged.data[p] ^= 1
    # A byte in the MW image's large unclaimed interval is outside our proof.
    gap = next(a + n for (a, n, _, _), b in zip(spans, spans[1:]) if a + n < b[0])
    damaged.data[damaged.offset(gap, 1)] ^= 1
    compare(reference, damaged, spans)


def disc_elf(folder, key):
    from srwz.iso9660 import member_map, scan_iso9660

    image, exe = DISCS[key]
    iso = folder / image
    entry = member_map(scan_iso9660(iso))[exe]
    with iso.open("rb") as f:
        f.seek(2048 * entry.extent_lba)
        raw = f.read(entry.size)
    require(len(raw) == entry.size, "truncated ISO member")
    return raw


def check(args):
    sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "decomp/sp/matching")]
    # Only the source fingerprint is taken from the build system.
    from choice_build import source_digest

    ledger = json.loads((ROOT / "decomp/battle/choices/build.json").read_bytes())
    for key in DISCS:
        info = ledger["editions"][key]
        ref = Elf((args.elf_dir / (key + ".elf")).read_bytes())
        require(
            sha256(ref.data).hexdigest() == info["reference_sha256"], key + " reference"
        )
        if args.isos:
            require(disc_elf(args.isos, key) == ref.data, key + " ISO member")
        require(source_digest(key) == info["source_sha256"], key + " sources")
        baseline = None
        for compiler, folder in zip(
            ledger["compilers"], (args.b50, args.b52), strict=True
        ):
            objdir = folder / ("sp-objects" if key == "sp" else "z-objects")
            objs = sorted(objdir.glob("*.o"))
            h = sha256()
            for obj in objs:
                h.update(obj.name.encode() + b"\0" + sha256(obj.read_bytes()).digest())
            gnu = Elf((folder / key / "joined.elf").read_bytes())
            mw = Elf((folder / key / "native.elf").read_bytes())
            parts = gnu.spans()
            compare(ref, gnu, parts)
            compare(ref, mw, parts)
            require(
                len(objs) == info["objects"]
                and dict(
                    objects=h.hexdigest(),
                    gnu=sha256(gnu.data).hexdigest(),
                    mw=sha256(mw.data).hexdigest(),
                )
                == info["products"][compiler],
                key + " " + compiler + " build hashes",
            )
            require(
                baseline is None or parts == baseline, "compiler layout disagreement"
            )
            baseline = parts
            sizes = Counter()
            for _, n, kind, _ in parts:
                sizes[kind] += n
            require(
                Counter(t for _, _, t, _ in parts) == info["mutations"]
                and sum(sizes.values()) == info["mw"]["checked_bytes"],
                "accounting",
            )
            hooks = sites(key, ref, parts)
            controls(ref, mw, parts, hooks["actor"])
            print(
                key,
                compiler,
                len(objs),
                "objects",
                info["mutations"]["code"],
                "functions",
                sizes["code"],
                "+",
                sizes["padding"],
                "+",
                sizes["data"],
                "=",
                sum(sizes.values()),
                "bytes, 10+2 sites, 4 mutations + 1 gap OK",
            )
    print("References:", "ISO members and ELFs" if args.isos else "ELFs only")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("elf_dir", type=Path)
    p.add_argument("b50", type=Path)
    p.add_argument("b52", type=Path)
    p.add_argument(
        "--isos", type=Path, help="read original Japanese SLPS members in place"
    )
    check(p.parse_args())
