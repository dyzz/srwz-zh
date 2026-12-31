"""Wire the project's current SP battle drawing code into the host probe.

These changes are made in memory for a separate wasm32 build. Neither
the matched source tree nor the on-disc animation or code is patched.
The scene slot and draw order come from battle_tick. HUD text and audio
services are still the offline driver's stubs.
"""
import subprocess

import translate


def sources(wide):
    return [wide / name for name in ("submit_wide.c", "emit_mesh_wide.c", "wide_units.c")]


def hud(path, out):
    """Use the battle packet walker from hud.S on one simulated REF chain.

    sim.cpp supplies v0/v1, HUD_ARENA, the end pointer and the opaque
    fade multiplier. No menu, video, field map or post-processing passes.
    The menu bounds and quick-battle label storage are private zeros.
    """
    chunk = path.read_text().split("\nhud_chunk:\n", 1)[1].split("\nhud_finish:\n", 1)[0]
    src = """.set noreorder
.set noat
.set menu_start, 0x2801800
.set menu_size, 0x2801804
.set quick_label_offset, 0x2801808
.text
hud_chunk:
""" + chunk + """
hud_finish:
 jr $ra
 nop
"""
    # The battle module also contains a hud.c. Keep its wasm object
    # separate from the temporary MIPS object, even on rebuilds.
    obj, raw = out / "obj/hud-gs.o", out / "obj/hud.bin"
    subprocess.run(["mipsel-linux-gnu-as", "-EL", "-mips3", "-mabi=o64", "--fatal-warnings", "-o", obj, "-"],
                   input=src, text=True, check=True)
    subprocess.run(["mipsel-linux-gnu-objcopy", "-O", "binary", "-j", ".text", obj, raw], check=True)
    code = translate.dis(raw.read_bytes(), 0x10000)
    program = translate.codegen("hudcode", code, {0: 0x10000})
    # battle_layer stores map_drawn=4. A regular UI pass would put
    # the two halves of the mist wipe in different coordinate systems.
    if "ra=4;v0=p;" not in program:
        raise ValueError("battle marker missing")
    (out / "wide.inc").write_text(program)


def instrument(path, original):
    """Mirror the hook sites in tools/widescreen/battle_code.py. Include
    the high track count and parent bits used by long_sequence.S, in
    both formats. Fail at build time when a hook can't be placed exactly.
    """
    def replace(old, new, n=1):
        nonlocal src
        if src.count(old) != n:
            raise ValueError(f"{path.name}: expected {n} references to {old!r}")
        src = src.replace(old, new)

    name = path.stem
    src = path.read_text() if name == "emit_mesh" else original(path)
    if name == "world":
        replace("        submit_bins(&renderer);", "        submit_wide(&renderer, layer);")
        replace("  submit_bins(&renderer);", "  submit_wide(&renderer, 0);")
        replace('#include "ak.h"', '#include "ak.h"\nextern void submit_wide(Renderer *, SceneLayer *);')
    elif name == "submit_wide":
        src = "extern void see(unsigned,void*,void*,void*,void*);\n" + src
        replace("      switch (p->a) {", "      GsPair *ptr = r->output; switch (p->a) {")
        replace("      }\n    }\n  }\n}", "      }\n      see(p->a,p,q->t,ptr,r->output);\n    }\n  }\n}")
    elif name == "emit_sprite":
        # The scalar PIXEL path stores a signed, truncated 12.4
        # coordinate in a u32. A direct negative float -> u32 is
        # undefined in C. wasm32 can turn it into zero, which would
        # paint across the screen instead of wrapping at the GS edge.
        # Match vu_fixed4 and let hud.S read the low halfword.
        for axis in (0, 1):
            replace(f"= 16.0f * vertex[i].v[{axis}];", f"= (u32)(int)(16.0f * vertex[i].v[{axis}]);")
    elif name == "emit_mesh":
        src = "extern void track_tile(void*,void*,void*);\n" + src
        replace("SEND_PAIR(r, filter, 20);", "track_tile(r->output,e,clut); SEND_PAIR(r, filter, 20);")
    elif name == "actor_draw":
        replace('#include "ak.h"', '#include "ak.h"\nextern void place_unit(Transform *, Transform *);')
        replace("combine_matrix(&a->combined,", "place_unit(&a->combined,", 2)
    elif name == "tick_child":
        replace("int tick_child(AnimNode *n, Pass *pass) {",
                "extern void push_mounted(AnimNode *, Pass *);\nint tick_child(AnimNode *n, Pass *pass) {")
        replace("copy_transform(&actor->scripted, &n->transform);",
                "copy_transform(&actor->scripted, &n->transform); push_mounted(n,pass);")
        replace("sh = (Shadow *)n->child;", "push_mounted(n,pass); sh = (Shadow *)n->child;")
    elif name in ("bind_node_keys", "view_sequence"):
        replace("data[0] * 4", "(data[0] | (((u32 *)data)[1] >> 30 << 8)) * 4")
    elif name == "build_children":
        replace("count = *(u8 *)p->cursor.seq;", "count = *(u8 *)p->cursor.seq | (((u32 *)p->cursor.seq)[1] >> 30 << 8);")
        replace("bin_at(b, n->keys.header->parent)",
                "bin_at(b, n->keys.header->parent | (((u32 *)p->cursor.seq)[i + 1] >> 30 << 8))")
    elif name == "part_nodes":
        replace("  u8 count;", "  u16 count;")
        replace("count = (u8)p->track.entries.count;", "count = p->track.entries.count;")
    return src
