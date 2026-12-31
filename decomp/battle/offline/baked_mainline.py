"""Inputs to the original Z and The Best versions of the offline probe.

Each build uses one stage snapshot from its own disc. Only the adapter in
the private output directory changes. The animation objects and import
table are the ones checked by mainline_build, including the mainline
phase driver and 4256-byte BattleContext.
"""
import json
from pathlib import Path
import re
import struct


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"expected one {old!r} in mainline adapter")
    return source.replace(old, new)


def drive(path, text):
    # This is the final per-display callback. The probe consumes the GS
    # packet chain itself. Keep all the phase transitions before it.
    if path.stem == "z_drive":
        return replace_once(text, "gfx = finish(gfx);", "")
    return text


def stage_addresses(edition, symbols, stage, wide, reference):
    if not (stage and wide and reference):
        raise ValueError("mainline needs --stage-init, --wide-address and --sp-init")
    mem, sp = Path(stage).read_bytes(), Path(reference).read_bytes()
    if len(mem) != 0x2000000 or len(sp) != len(mem):
        raise ValueError("expected two 32 MiB EE snapshots")

    def word(at):
        return struct.unpack_from("<I", mem, at)[0]

    current = word(symbols["context"])
    if current != {"original": 0x5239B0, "best": 0x5241B0}[edition]:
        raise ValueError("unexpected battle context for this edition")
    if not (0 < wide < len(mem) - 8 and wide % 4 == 0 and word(wide) == 1):
        raise ValueError("expected the live widescreen flag in the stage snapshot")
    cosine, rng, mult = {
        "original": (0x435E00, 0x417740, 0x439E28),
        "best": (0x4365F0, 0x417EC0, 0x43A618),
    }[edition]
    if (mem[cosine:cosine + 16] != sp[0x4A9700:0x4A9710]
            or mem[mult:mult + 8] != sp[0x4AD9A8:0x4AD9B0]
            or not 0x410000 < word(rng) < 0x420000):
        raise ValueError("math tables or RNG disagree with the edition")
    return {
        0x4EE928: symbols["decode_flag"], 0x4A9700: cosine, 0x4AD9A8: mult, 0x472E80: rng,
        0x68C9CC: symbols["gfx"], 0x68B5C0: symbols["renderer"], 0x6B0250: symbols["renderer"] + 0x24C90,
        0x685870: symbols["active_battle"], 0x685C80: symbols["actor_groups"], 0x685CB0: symbols["actor_groups"] + 48,
        0x75E6FC: symbols["turn_index"], 0x75D140: symbols["cache_a"], 0x75DC00: symbols["turns"],
        0x5A2C30: current, 0x5A2C38: current + 8, 0x5A3940: current + 3328,
        0x81DA50: wide, 0x81DA54: wide + 4,
    }


def sp_address(snapshot, expected=None):
    """Read the flag exported by the SP battle code in the selected boot."""
    if snapshot is None:
        if expected is not None:
            raise ValueError("SP --wide-address needs the matching --sp-init")
        return 0x81DA50  # Legacy v16 boot.
    with Path(snapshot).open("rb") as f:
        if f.seek(0, 2) != 0x2000000:
            raise ValueError("expected a 32 MiB SP snapshot")
        f.seek(0x8C0000)
        magic, wide = struct.unpack("<8sI", f.read(12))
        if (magic != b"SRWZAR01" or not 0 < wide <= 0x2000000 - 8 or wide % 4
                or expected is not None and wide != expected):
            raise ValueError("unexpected SP widescreen descriptor")
        f.seek(wide)
        if struct.unpack("<I", f.read(4))[0] != 1:
            raise ValueError("expected a wide SP capture")
    return wide


def adapter(src, dst, addresses, *, mainline=True):
    """Map only complete hexadecimal constants in the host translation units."""
    dst.mkdir(exist_ok=True)

    def mapped(match):
        value = int(match[0], 16)
        return hex(addresses[value]) if value in addresses else match[0]

    for name in ("audit.hpp", "gallery.hpp", "signature.hpp", "raster.hpp", "measure.hpp",
                 "timing.hpp", "baked_waits.hpp", "baked_samples.hpp", "baked_ground.hpp",
                 "baked_shadow.hpp", "sim.cpp", "adapter.c", "support.c"):
        s = re.sub(r"\b0x[\da-fA-F]+", mapped, (src / name).read_text())
        if not mainline:
            (dst / name).write_text(s)
            continue
        if name == "adapter.c":
            s = replace_once(s, "void start_offline(void) { phase_prepare(); }",
                             "extern int battle_drive(int,int*);\n"
                             "void start_offline(void) { int status=0; playback_phase=0; battle_drive(0x30519950, &status); }")
        elif name == "sim.cpp":
            s = re.sub(r"\b4296\b", "4256", s)
            s = replace_once(s, "if (id == 25", "if (id == 24")
            s = replace_once(s, "disc_timing.request(id,", "disc_timing.request(id + 1,")
        elif name == "audit.hpp":
            s = replace_once(s, "name != 19", "name != 18")
        elif name == "signature.hpp":
            s = replace_once(s, "id == 18", "id == 17")
        (dst / name).write_text(s)


def inputs(edition, source, folder, stage, wide, reference):
    import mainline_build as z

    receipt = json.loads((z.Z / "build.json").read_bytes())["editions"][edition]
    objects = [p for p in z.source_files() if p.suffix == ".c"]
    _, tables = z.specs(edition)
    symbols = {row["symbol"]: int(row[edition], 0) for row in z.match.rows(z.Z / "imports.tsv")}
    symbols.update({r["symbol"]: int(r["address"], 0) for r in tables})
    addresses = stage_addresses(edition, symbols, stage, wide, reference)
    adapter(source, folder, addresses)
    symbols["wide_enabled"] = wide
    return receipt, z.source_digest, objects, symbols, ["-DSRWZ_MAINLINE=1", "-I" + str(z.Z)]
