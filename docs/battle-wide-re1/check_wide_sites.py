"""Find the ordinary battle wide hooks by caller and branch on each disc."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from capture_wide_routes import wide
from entry_control import eq, write
from script_assets import require
import choice_build as cb
import choice_record
import core_graph as cg
import match
import mwlink
from widescreen import build as wide4


def resolve(key, text, layout):
    functions = {r["symbol"]: (int(r["address"], 0), int(r["size"])) for r in layout}

    def start(name):
        return functions[name][0]

    defs, hooks, checks = wide4.graphics_layout(key)
    hook = {label: pc for pc, (label, _) in hooks.items()}
    for pc in (
        hook["battle_layer"],
        hook["battle_row"],
        defs["BATTLE_CULL"],
        hook["hud_submit"],
        hook["display_output"],
    ):
        eq(cg.word(text, pc), checks[pc], "v4 hook " + hex(pc))
    eq(defs["BATTLE_DRAW"], start("submit_bins"), "scene bins")
    child, size = functions["tick_child"]
    routes = {
        r["types"]: r
        for r in cg.child_routes(
            text, start=child, end=child + size, matrix=start("combine_matrix")
        )
    }
    actor = int(routes["128,129"]["parent"], 0)
    shadow = int(routes["130,131"]["parent"], 0)
    portrait = int(routes["default"]["scene"], 0) - 28
    origin = portrait - 8
    eq(
        cg.word(text, origin),
        wide4.branch(start("sprite_transform")),
        "local transform",
    )
    eq(cg.word(text, portrait), 0x924201AE, "child output bit selector")
    p, n = functions["battle_tick"]
    submits = [
        i
        for i in range(p, p + n, 4)
        if cg.word(text, i) == wide4.branch(start("submit_bins"))
    ]
    require(len(submits) == 2 and submits[0] == hook["battle_layer"], "two submissions")
    sites = [
        ("v4", "battle_layer", "battle_tick", hook["battle_layer"]),
        ("v4", "battle_row", "emit_mesh", hook["battle_row"]),
        ("v4", "battle_cull", "emit_mesh", defs["BATTLE_CULL"]),
        ("v16", "pass15", "tick_part", start("tick_part") + 0xE0),
        ("v16", "actor", "tick_child", actor),
        ("v16", "shadow", "tick_child", shadow),
        ("v16", "panel14", "tick_child", origin),
        ("v21", "material", "emit_sprite", start("emit_sprite") + 0x6170),
        ("v21", "row", "emit_mesh", start("emit_mesh") + 0x600),
        ("v21", "portrait", "tick_child", portrait),
    ]
    # The other four v16/v21 writes are inside the injected v4 program.
    if key == "sp":
        for rev, label, _, pc in sites:
            if rev == "v21":
                a, b, _ = wide.HOOKS[label]
                eq((pc, text[pc - cg.BASE : pc + 8 - cg.BASE].hex()), (a, b), label)
        eq(
            (sites[3][-1], actor, shadow, origin),
            (0x2FF610, 0x300B98, 0x3012B8, 0x3016C8),
            "v16 sites",
        )
    addresses = [pc for _, _, _, pc in sites]
    require(len(set(addresses)) == len(sites), "overlapping sites")
    for label in ("hud_submit", "display_output"):
        require(
            all(not a <= hook[label] < a + s for a, s in functions.values()),
            "outer display site",
        )
        sites.append(("v4", label, "", hook[label]))
    result = []
    for rev, label, name, pc in sites:
        if name:
            addr, n = functions[name]
            require(addr <= pc <= addr + n - 8 and not pc % 4, "hook extent")
        result.append(
            dict(
                version=rev,
                site=label,
                owner=name,
                edition=key,
                pc=hex(pc),
                offset=hex(pc - start(name)) if name else "",
                first=hex(cg.word(text, pc)),
                second=hex(cg.word(text, pc + 4)),
            )
        )
    return result


def collect(folder, roots):
    builds = choice_record.report()["versions"]
    rows = []
    for key in cb.ED:
        _, text = cb.sb.reference(folder, key)
        layout, tables = cb.settings(key)
        sites = resolve(key, text, layout)
        for root in roots:
            gnu = (root / key / "joined.elf").read_bytes()
            ranges = match.joined_ranges(gnu, text, layout, tables)
            eq(
                sum(map(len, ranges.values())),
                builds[key]["mw"]["checked_bytes"],
                "link size",
            )
            native = mwlink.section((root / key / "native.elf").read_bytes(), "MAIN")
            for a, b in ranges.items():
                eq(native[a - cg.BASE : a + len(b) - cg.BASE], b, "MW vs GNU")
        print(
            key,
            len(sites) - 2,
            "battle sites",
            len({r["owner"] for r in sites if r["owner"]}),
            "functions",
        )
        rows.extend(sites)
    for label in ("battle_row", "battle_cull", "pass15", "material", "row", "portrait"):
        require(
            len({(r["first"], r["second"]) for r in rows if r["site"] == label}) == 1,
            "relocated instructions",
        )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("builds", nargs="+", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    path = Path(__file__).with_name("wide-sites.csv")
    with TemporaryDirectory() as tmp:
        f = Path(tmp) / path.name
        write(f, collect(args.folder, args.builds))
        if args.write:
            path.write_bytes(f.read_bytes())
        else:
            eq(f.read_bytes(), path.read_bytes(), path.name)
