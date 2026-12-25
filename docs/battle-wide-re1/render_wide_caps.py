"""Offline renders of SP battle backgrounds through the matched emit_mesh (4:3)
and emit_mesh_wide (16:9 with top/bottom caps), to look at the cap seams.

No emulator. The C harness decomp/sp/matching/tests/mesh_wide.c runs each
layer with the frame's real camera sprite and returns every tile's map-space
rectangle and UVs; the cell is carried in the UV (STRIDE per grid column and
row).
Textures are read here (PSMT8, CSM1 palette), modulated by the layer colour,
blended with ALPHA_1 in layer order, and the frame is sampled through the
16:9 view corners. Scroll shifts are 0; draw passes are merged in layer order.

Each PNG: top the 4:3 path seen through the 16:9 frame (black where nothing
is drawn), bottom emit_mesh_wide; grey ticks mark the 4:3 edges. Caps draw
across the whole output (the harness checks that nothing narrows
SCISSOR_1). By default the clock picked keeps 4:3 inside the capped edges;
--inside picks one where 4:3 sees past one, so the caps enter the 4:3
window.
"""

import argparse
import ctypes as ct
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

from wide_player import Scanner, library, media
from script_assets import ROOT
from tbg import Background, wide_only

MATCHING = ROOT / "decomp/sp/matching"
HALF169 = 640 / 3
STRIDE = 256
SCALE = 2  # output pixels per scene unit (640 x 448 for 4:3)
W, H = round(2 * HALF169 * SCALE), 224 * SCALE
FULL = (0, 639)  # SCISSOR_1 columns as recorded


class Sprite(ct.Structure):
    _fields_ = [
        ("x", ct.c_short), ("y", ct.c_short), ("z", ct.c_short), ("w", ct.c_short),
        ("sx", ct.c_float), ("sy", ct.c_float), ("rot", ct.c_float),
        ("color", ct.c_ubyte * 4), ("a", ct.c_uint), ("b", ct.c_uint),
        ("u", ct.c_short), ("v", ct.c_short), ("du", ct.c_short), ("dv", ct.c_short),
        ("cx", ct.c_short), ("cy", ct.c_short), ("m", ct.c_ubyte * 8),
    ]


def mesh_lib(folder):
    path = Path(folder) / "mesh_wide.so"
    subprocess.run(
        ["clang", "-std=c11", "-O2", "-I.", "-Ibattle", "-I../wide", "-shared", "-fPIC",
         "-w", "-ffp-contract=off", "-fno-strict-aliasing", "tests/mesh_wide.c", "-o",
         str(path)], cwd=MATCHING, check=True)
    lib = ct.CDLL(str(path))
    f = ct.c_float
    lib.mesh_blend.argtypes = [ct.c_int]
    lib.mesh_setup.argtypes = [ct.c_int]
    lib.mesh_band.argtypes = [ct.c_int] * 2
    lib.mesh_probe.argtypes = [ct.POINTER(Sprite), f] + [ct.c_int] * 6 + [
        f, f, f, ct.POINTER(f), ct.c_int, ct.POINTER(ct.c_short)]
    lib.mesh_clips.argtypes = [ct.POINTER(ct.c_int), ct.c_int]
    return lib


def tiles(lib, bg, m, cam, face, half):
    """One layer's tiles, with the bands bake_wide_backgrounds.py gives it."""
    lib.mesh_blend(m.blend if m.rgba[3] >= 128 or wide_only(m) else 0)
    lib.mesh_setup(STRIDE)
    lib.mesh_band(bg.band.get((id(m), 1), -1), bg.band.get((id(m), 0), -1))
    cap = 16384
    out = (ct.c_float * (8 * cap))()
    bounds = (ct.c_short * 4)()
    n = lib.mesh_probe(ct.byref(cam), face, m.x, m.y, m.w, m.h, m.nx, m.ny, 0.0, 0.0,
                       half, out, cap, bounds)
    if n < 0 or n > cap:
        raise ValueError(f"mesh_probe {n}")
    clips = (ct.c_int * (2 * cap))()
    if lib.mesh_clips(clips, cap) != n:
        raise ValueError("mesh_clips")
    return [out[8 * i : 8 * i + 8] + [tuple(clips[2 * i : 2 * i + 2])] for i in range(n)]


def paint(canvas, bg, m, rects, origin, wide):
    """Draw one layer's tiles onto a map-space canvas (SCALE px per unit)."""
    col = np.array(m.rgba, np.float32)
    if wide and wide_only(m):
        col[3] = 128
    a, b_, c, d = m.blend & 3, m.blend >> 2 & 3, m.blend >> 4 & 3, m.blend >> 6 & 3
    for x0, y0, x1, y1, u0, v0, u1, v1, clip in rects:
        if clip != FULL:
            raise ValueError(f"SCISSOR_1 narrowed to {clip}")
        u0, u1, v0, v1 = int(u0), int(u1), int(v0), int(v1)
        lo, hi = min(v0, v1), max(v0, v1)
        cx, cu = divmod(u0, STRIDE)
        cy, cv = divmod(lo, STRIDE)
        tu, tv, _, pic, pal, _ = m.tiles[m.grid[cy * m.nx + cx]]
        idx = bg.pixels[pic][tv + cv : tv + cv + hi - lo, tu + cu : tu + cu + u1 - u0]
        if v0 > v1:
            idx = idx[::-1]
        tex = bg.luts[pal][idx] * col / 128.0
        tex = np.repeat(np.repeat(tex, SCALE, 0), SCALE, 1)
        px, py = round((x0 - origin[0]) * SCALE), round((y0 - origin[1]) * SCALE)
        h, w = tex.shape[:2]
        sx0, sy0 = max(px, 0), max(py, 0)
        sx1, sy1 = min(px + w, canvas.shape[1]), min(py + h, canvas.shape[0])
        if sx0 >= sx1 or sy0 >= sy1:
            continue
        t = tex[sy0 - py : sy1 - py, sx0 - px : sx1 - px]
        dst = canvas[sy0:sy1, sx0:sx1]
        cs, alpha = t[..., :3], t[..., 3:4]
        cd = dst[..., :3]
        # ALPHA_1: (A - B) * C / 128 + D; Ad and FIX taken as 128.
        pick = lambda k: cs if k == 0 else cd if k == 1 else 0.0
        factor = alpha if c == 0 else 128.0
        new = np.clip((pick(a) - pick(b_)) * factor / 128.0 + pick(d), 0, 255)
        dst[..., :3] = new
        dst[..., 3] = 1


def frame(canvas, origin, corners):
    """Sample the map canvas through the 16:9 view (corners as view_seq)."""
    c = np.array(corners, np.float32).reshape(4, 2)
    j = (np.arange(W) + 0.5) / W
    i = (np.arange(H) + 0.5) / H
    mx = c[0, 0] + np.outer(np.ones(H), (c[1, 0] - c[0, 0]) * j) + np.outer((c[2, 0] - c[0, 0]) * i, np.ones(W))
    my = c[0, 1] + np.outer(np.ones(H), (c[1, 1] - c[0, 1]) * j) + np.outer((c[2, 1] - c[0, 1]) * i, np.ones(W))
    px = np.floor((mx - origin[0]) * SCALE).astype(int)
    py = np.floor((my - origin[1]) * SCALE).astype(int)
    ok = (px >= 0) & (py >= 0) & (px < canvas.shape[1]) & (py < canvas.shape[0])
    img = np.zeros((H, W, 3), np.uint8)
    img[ok] = canvas[py[ok], px[ok], :3].astype(np.uint8)
    return img, mx, my


def render(lib, bg, cam, face, corners, half):
    xs, ys = corners[0::2], corners[1::2]
    origin = (int(np.floor(min(xs))) - 2, int(np.floor(min(ys))) - 2)
    size = (int((max(ys) - origin[1] + 4) * SCALE), int((max(xs) - origin[0] + 4) * SCALE))
    canvas = np.zeros((*size, 4), np.float32)
    for m in bg.layers:
        paint(canvas, bg, m, tiles(lib, bg, m, cam, face, half), origin, half > 0)
    return frame(canvas, origin, corners)


def worst(sc, top_seq, bg, face, inside=False):
    """Clock of the sequence with the farthest 16:9 reach past the stack's
    covered edges while every 4:3 corner stays inside them, or
    (inside) while 4:3 itself sees past one of them."""
    lo = bg.cap_top if bg.cap_top is not None else bg.top
    hi = bg.cap_bottom if bg.cap_bottom is not None else bg.bottom
    n = top_seq["length"]
    best = None
    for half in (HALF169, 160.0):
        buf = (ct.c_float * (8 * n))()
        sc.c.view_seq(top_seq["handle"], n, face, half, buf)
        if half == HALF169:
            wide = [list(buf[8 * t : 8 * t + 8]) for t in range(n)]
        else:
            narrow = [list(buf[8 * t : 8 * t + 8]) for t in range(n)]
    for t in range(n):
        ny = narrow[t][1::2]
        # As emit_mesh_wide's gate: the 4:3 bounds strictly inside the edge.
        if (int(min(ny)) <= lo or int(max(ny)) >= hi) != inside:
            continue
        wy = wide[t][1::2]
        reach = max(lo - min(wy), max(wy) - hi)
        if best is None or reach > best[0]:
            best = (reach, t)
    return best, wide


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cases", nargs="+", help="slot:archive:twp:bank:seq:face[:clock]")
    p.add_argument("--out", type=Path, default=ROOT / "work/analysis/wide-scan/caps-render")
    p.add_argument("--data", type=Path, help="decoded member to draw instead of the disc's")
    p.add_argument("--inside", action="store_true",
                   help="pick a clock where 4:3 sees past a capped edge")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        sc = Scanner(tmp)
        sc.c.view_seq.argtypes = [ct.c_int, ct.c_int, ct.c_float, ct.c_float, ct.c_void_p]
        sc.c.seq_camera.argtypes = [ct.c_int, ct.c_int, ct.POINTER(Sprite)]
        lib = mesh_lib(tmp)
        for case in args.cases:
            slot, archive, twp, bank, seq, face, *clock = case.split(":")
            slot, twp, bank, seq, face = int(slot), int(twp), int(bank), int(seq), float(face)
            bg = Background(slot, args.data and args.data.read_bytes())
            lib_ = library(sc, *media(archive, twp), ())
            r = lib_.res[bank][0]
            top_seq = lib_.seq(bank, r.table.index(seq))
            best, wide = worst(sc, top_seq, bg, face, args.inside)
            if best is None:
                print(case, "no clock of that kind")
                continue
            reach, t = best
            if clock:
                t = int(clock[0])
            cam = Sprite()
            sc.c.seq_camera(top_seq["handle"], t, ct.byref(cam))
            panels = []
            for half in (0.0, HALF169):
                img, mx, my = render(lib, bg, cam, face, wide[t], half)
                panels.append(img)
            out = np.concatenate([panels[0], np.full((6, W, 3), 255, np.uint8), panels[1]])
            im = Image.fromarray(out)
            dr = ImageDraw.Draw(im)
            x43 = (W - 640) // 2
            for y0 in (0, H + 6):
                for x in (x43, x43 + 640):
                    dr.line([(x, y0), (x, y0 + 10)], fill=(160, 160, 160))
                    dr.line([(x, y0 + H - 10), (x, y0 + H)], fill=(160, 160, 160))
            name = (f"slot{slot:03d}-{archive}{twp:04d}-b{bank}-s{seq}-f{int(face):+d}-c{t}"
                    f"{'-inside' if args.inside else ''}.png")
            im.save(args.out / name)
            print(name, f"reach {reach:.0f}", f"stack {bg.top}..{bg.bottom}",
                  f"capped {bg.cap_top}..{bg.cap_bottom}", flush=True)


if __name__ == "__main__":
    main()
