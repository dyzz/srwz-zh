"""Build the local SP display probe from the checked animation C sources.

Use wasm32 for the EE's 32-bit pointers and the host compiler for the GS probe.
The patched IR and all outputs stay in the private working directory.
"""

from pathlib import Path
import os
import re
import sys
import hashlib
import subprocess
import json
import translate

HERE = Path(__file__).resolve().parent
R = HERE.parents[2]
M = R / "decomp/sp/matching"
sys.path.insert(0, str(M))
import match  # noqa: E402
import animation_build as ab  # noqa: E402

D = Path.cwd()
layout, tables = ab.specs()
symbols = {
    n: int(a, 0)
    for n, a in re.findall(
        r"(\w+)\s*=\s*(0x[0-9A-Fa-f]+)",
        match.linker_symbols(True) + (ab.A / "symbols.ld").read_text(),
    )
}
symbols.update({r["symbol"]: int(r["address"], 0) for r in tables})
C = [
    "clang",
    "--target=wasm32-unknown-unknown",
    "-ffreestanding",
    "-mbulk-memory",
    "-O2",
    "-ffp-contract=off",
    "-fno-strict-aliasing",
    "-nostdinc",
    "-Wno-int-conversion",
    "-Wno-incompatible-pointer-types",
    "-Wno-return-type",
    "-Wno-constant-conversion",
    "-Wno-pointer-sign",
    "-Wno-unused-value",
    "-I" + str(M),
    "-I" + str(M / "battle"),
    "-I" + str(M / "animation"),
]
files = [
    p
    for p in match.sources(ab.ROOTS, {r["unit"] for r in layout + tables})
    if p.suffix == ".c"
]


def instrument(path):
    def change(source, old, new):
        n = 5 if old == "child_pose(n, pass);" else 1
        if source.count(old) != n:
            raise ValueError(
                f"{path.name} has {source.count(old)} matches for {old!r}, expected {n}"
            )
        return source.replace(old, new)

    source = path.read_text()
    if path.stem == "submit":
        source = "extern void see(unsigned,void*,void*,void*,void*);\n" + source
        source = change(
            source, "switch (p->a) {", "GsPair *ptr=r->output; switch (p->a) {"
        )
        source = change(
            source,
            "        }\n      }",
            "        }\n        see(p->a,p,q->t,ptr,r->output);\n      }",
        )
    if path.stem == "tick_child":
        source = change(source, '#include "ak.h"', (M / "battle/ak.h").read_text())
        source = (
            "extern void hook(unsigned,void*);extern void child(void*,void*);\n"
            + source
        )
        source = change(
            source,
            "  sprite_transform(&n->transform, &n->keys.output.image);",
            "  sprite_transform(&n->transform, &n->keys.output.image); hook(1, n);",
        )
        source = change(
            source,
            "  n->keys.output.draw.bank = pass->c->id;",
            "  hook(2,n); n->keys.output.draw.bank = pass->c->id;",
        )
        source = change(
            source, "child_pose(n, pass);", "child_pose(n, pass); child(n,pass);"
        )
    if path.stem == "part_nodes":
        source = "extern void hook(unsigned,void*);\n" + change(
            source,
            "  for (i = 1; i < count; i++) {",
            "  hook(0,p); for (i = 1; i < count; i++) {",
        )
    if path.stem == "emit_sprite":
        source = "extern void track_tile(void*,void*,void*);\n" + change(
            source,
            "clut = &tex->palettes[p->m[2] & 7];",
            "clut = &tex->palettes[p->m[2] & 7]; track_tile(r->output,e,clut);",
        )
    if path.stem == "emit_mesh":
        source = (
            "extern void project_column(void*,int);extern int project_row(void*,void*,void*,void*,int,int,int,int);extern void track_tile(void*,void*,void*);\n"
            + source
        )
        source = change(
            source,
            "u8 firstX = 1;",
            "u8 firstX = 1; int wide = *(volatile int *)0x81da50; if (wide && (m->tiles->width * m->tiles->w)==960) right=544;",
        )
        source = change(
            source,
            "s16 scrollX = p->state->shift[i].x;",
            """s16 scrollX = p->state->shift[i].x;
          if(wide) scrollX=project_row(m,vertex,&dx,&dy,startX,scrollX,z,rotated);""",
        )
        source = change(
            source,
            "if (x + partX < p->state->left)",
            "if (x + partX < (wide ? -544 : p->state->left))",
        )
        source = change(
            source, "if (x > p->state->right)", "if (x > (wide ? 544:p->state->right))"
        )
        source = change(
            source,
            "else if (offsetX + m->tiles->width >\n                       (u16)(m->tiles->width * m->tiles->w))",
            "else if (offsetX + m->tiles->width >\n                       (wide && m->tiles->width*m->tiles->w==960?1120:(u16)(m->tiles->width * m->tiles->w)))",
        )
        source = change(
            source,
            "if (x + partX < (wide ? -544 : p->state->left))",
            "if(wide && !offsetX)project_column(vertex,z); if (x + partX < (wide ? -544 : p->state->left))",
        )
        source = change(
            source,
            "SEND_PAIR(r, filter, 20);",
            "track_tile(r->output,e,clut); SEND_PAIR(r, filter, 20);",
        )
    return source


def compile1(path):
    dst = D / "obj" / (path.stem + ".o")
    source = instrument(path)
    cc = C + ["-I" + str(path.parent)]
    ir = subprocess.check_output(
        cc + ["-S", "-emit-llvm", "-x", "c", "-", "-o", "-"], input=source, text=True
    )
    if "fdiv float" in ir:
        ir = ir.replace(
            'target triple = "wasm32-unknown-unknown"',
            'target triple = "wasm32-unknown-unknown"\ndeclare float @nearest_div(float, float)',
        )
        ir = re.sub(
            r"fdiv float ([^, ]+), ([^, \n]+)",
            r"call float @nearest_div(float \1, float \2)",
            ir,
        )
        assert "fdiv " not in ir and "declare float @nearest_div" in ir
    # resolve imported EE storage using the same addresses as the battle link
    ext = set(
        re.findall(r"^@(\w+) = external(?: \w+)* (?:global|constant) ", ir, flags=re.M)
    )
    missing = ext - symbols.keys()
    if missing:
        raise ValueError((path.stem, "unknown imports", sorted(missing)))
    ir = re.sub(
        r"^@(\w+) = external(?: \w+)* (?:global|constant) .*\n",
        lambda m: "" if m[1] in symbols else m[0],
        ir,
        flags=re.M,
    )
    ir = re.sub(
        r"@(\w+)\b",
        lambda m: f"inttoptr (i32 {symbols[m[1]]} to ptr)"
        if m[1] in ext and m[1] in symbols
        else m[0],
        ir,
    )
    (D / "obj" / (path.stem + ".ll")).write_text(ir)
    subprocess.run(
        [
            "clang",
            "--target=wasm32-unknown-unknown",
            "-O2",
            "-mbulk-memory",
            "-x",
            "ir",
            "-",
            "-c",
            "-o",
            dst,
        ],
        input=ir,
        text=True,
        check=True,
    )
    return dst


def build():
    receipt = json.loads((ab.A / "build.json").read_bytes())
    if (
        ab.source_digest(layout, tables) != receipt["source_sha256"]
        or len(files) != receipt["objects"]
    ):
        raise ValueError("Animation source and matching receipt disagree")
    if not __debug__:
        raise RuntimeError("Keep Python assertions enabled")
    (D / "obj").mkdir(exist_ok=True)
    translate.gen(D / "start2/init.mem")
    subprocess.run(C + ["-fsyntax-only", M / "tests/battle_layout.c"], check=True)
    add = [HERE / "adapter.c", HERE / "support.c"]
    if len({p.stem for p in files + add}) != len(files) + len(add):
        raise ValueError("Duplicated object name")
    a = [compile1(p) for p in files + add]
    exports = "battle_tick tick_scene tick_part tick_child submit_bins combine_matrix update_view compose_scene reset_transform emit_sprite emit_mesh bind_part tick_root".split()
    exports += ["run_frame", "start_offline", "scene_time"]
    cmd = (
        [
            "wasm-ld",
            "--threads=1",
            "--no-entry",
            "--allow-undefined",
            "--global-base=33554432",
            "-z",
            "stack-size=1048576",
            "--initial-memory=1879113728",
        ]
        + ["--export=" + x for x in exports]
        + a
        + ["-o", "decomp.wasm"]
    )
    subprocess.run(cmd, check=True)
    subprocess.run(["wasm2c", "-n", "sp", "decomp.wasm", "-o", "wasm.c"], check=True)
    prefix = Path(os.getenv("PREFIX", "/opt/homebrew"))
    flags = [
        "-O3",
        "-ffp-contract=off",
        "-frounding-math",
        "-I" + str(prefix / "include"),
        "-I" + str(D),
    ]
    subprocess.run(["clang", "-c", *flags, "wasm.c", "-o", "wasm.o"], check=True)
    subprocess.run(
        [
            "clang++",
            "-std=c++20",
            *flags,
            "-fno-strict-aliasing",
            "-L" + str(prefix / "lib"),
            str(HERE / "sim.cpp"),
            "wasm.o",
            "-lwasm-rt-impl",
            "-lcrypto",
            "-o",
            "sim.new",
        ],
        check=True,
    )
    if ab.source_digest(*ab.specs()) != receipt["source_sha256"]:
        raise ValueError("Sources changed while compiling")
    (D / "sim.new").replace(D / "sim")
    filesums = {
        f: hashlib.sha256((D / f).read_bytes()).hexdigest()
        for f in ["wide.inc", "decomp.wasm", "sim"]
    }
    info = {
        "source_sha256": receipt["source_sha256"],
        "animation_objects": len(files),
        "adapter_objects": len(add),
        "local_sha256": filesums,
    }
    (D / "offline-build.json").write_text(json.dumps(info, indent=2) + "\n")
    print(json.dumps(info))


if __name__ == "__main__":
    build()
