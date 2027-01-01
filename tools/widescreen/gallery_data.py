"""16:9 versions of the full-screen effects of the stage events and the SP gallery, made from the disc's own data.

An effect of EFF/VEFF2DX.BIN draws every frame as a list of quads in a 640x224
field. The 16:9 output narrows X to three quarters, so a field shows 427 units
to each side of the centre instead of 320. The pictures keep their size:

- a frame (destination-alpha mask or black side bars) is widened by 4/3 and so
  keeps its share of the screen; a mask with an outline of its own is not,
- flat and gradient layers are drawn on to the new edge, a layer that covers
  the frame at an angle is widened by 4/3,
- a picture that ends at the old edge gets its drawn sides (ART) where the
  folder of drawings has them, otherwise its outer strip is drawn wider.

Nothing is mirrored and nothing is decided at run time.
"""
import math
import struct
import sys
from collections import defaultdict
from functools import cached_property
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from special_disc.event_gallery.subtitles import _pack_records, decode, records  # noqa: E402
from srwz.codec import decode_production, encode  # noqa: E402
from srwz.parallel import map_processes  # noqa: E402

EFFECTS = (237, 238, *range(240, 270), 271, 272, 273, 274, 280, 281, 282, 283, *range(288, 295), 297, 298)
DRAWINGS = Path(__file__).resolve().parents[2] / "work/codex-handoff/gallery/drawn"
HALF, WIDE = 320, 430  # half the field in 4:3, and in 16:9 with a small margin
ALL = (0, 1 << 16)
# inset: clocks of small windows that keep their place; edge: least mean alpha (percent) of a cut picture edge.
# strip: most units at the edge of a picture (by its UV) that are drawn wider; keep: pictures that stay as they are;
# padded: the cut pictures have empty texels behind the cut;
# spread: clouds and the like among the turned pictures, which are widened as a whole;
# round: a turning ball or ring is never widened; wide: pieces of a curtain, rays or chains across the field, widened together;
# shades: soft shades at the sides, which are not the black bars they look like.
OPTIONS = {240: {"strip": {(0, 0, 176, 256): 16, (176, 0, 88, 184): 2, (0, 0, 88, 184): 2, (96, 0, 88, 184): 2},
                 "keep": {(192, 0, 128, 128)}},
           256: {"edge": 15, "spread": {(128, 128, 128, 128)}}, 264: {"spread": {(0, 0, 128, 128)}},
           267: {"inset": (400, 448), "strip": {(0, 232, 400, 280): 8},
                 "keep": {(0, 64, 136, 128), (136, 64, 136, 128), (400, 272, 96, 120), (400, 392, 96, 120),
                          (400, 176, 48, 96), (448, 176, 48, 96)}},
           257: {"round": True}, 259: {"keep": {(432, 368, 64, 64)}},
           268: {"edge": 8, "wide": {(0, 456, 512, 24), (0, 480, 512, 32)}}, 282: {"padded": True}, 273: {"inset": ALL}, 297: {"inset": (0, 760)},
           298: {"strip": {(0, 0, 256, 256): 8}},
           **dict.fromkeys((237, 289), {"round": True, "keep": {(0, 144, 120, 112)}}),
           **dict.fromkeys((260, 291, 292, 293, 294), {"round": True}), 245: {"round": True, "shades": True},
           244: {"wide": {(u, v, w, h) for u, v, w in ((0, 16, 232), (240, 32, 192)) for h in range(1, 257)}},
           265: {"wide": {(384, 128, 128, 128), (320, 0, 64, 256)}},  # rays and streaks that end just outside 4:3
           269: {"edge": 5, "strip": {(0, 0, 312, 256): 24}}, **dict.fromkeys((281, 290), {"inset": ALL}),
           288: {"inset": ALL, "wide": {(24, 136, 216, 16), (0, 136, 240, 16)}}}
# Pictures whose missing sides are drawn by hand: effect, name, picture byte of the quad, palette byte, (u, v, w, h).
ART = (
    (238, "face-chin", 0x0C, 0x04, (8, 208, 408, 48)),
    (240, "cockpit", 0x00, 0x00, (0, 0, 128, 184)),
    (240, "cockpit-front", 0x04, 0x01, (0, 0, 176, 256)),
    (255, "satellite", 0x0C, 0x03, (0, 0, 168, 144)),
    (255, "garrod-collar", 0x08, 0x02, (344, 0, 72, 144)),
    (256, "sirius", 0x01, 0x68, (0, 384, 384, 128)),
    (256, "silvia", 0x01, 0x60, (0, 256, 384, 128)),
    (264, "gravion", 0x00, 0x02, (152, 112, 360, 400)),
    (265, "pilot-left", 0x00, 0x02, (0, 368, 80, 144)),
    (265, "pilot-right", 0x00, 0x07, (400, 368, 80, 144)),
    (267, "getter-head", 0x00, 0x01, (0, 232, 400, 280)),
    (268, "pilot-top", 0x04, 0x01, (0, 0, 512, 256)),
    (268, "pilot-left", 0x04, 0x03, (0, 256, 256, 256)),
    (268, "pilot-right", 0x04, 0x04, (256, 256, 256, 256)),
    (297, "chest", 0x00, 0x05, (272, 152, 240, 200)),
    (297, "shoulders", 0x00, 0x05, (272, 56, 240, 96)),
    (298, "gun-tail", 0x04, 0x02, (256, 0, 256, 256)),
    (298, "gun-body", 0x04, 0x02, (0, 0, 256, 256)),
    (298, "gun-muzzle", 0x04, 0x02, (256, 256, 256, 144)),
)
# Layers over a drawn picture: effect, picture, palette, uv, the drawing, its silhouette or nothing beside it.
OVER = (
    (267, 0x00, 0x04, (0, 232, 400, 280), "getter-head", False),
    (298, 0x04, 0x04, (256, 0, 256, 256), "gun-tail", True),
    (298, 0x04, 0x04, (0, 0, 256, 256), "gun-body", True),
    (298, 0x04, 0x04, (256, 256, 256, 144), "gun-muzzle", True),
)
# Drawings with soft shading, which is brought in line with the picture beside it.
EVEN = {(267, "getter-head")}
# Light around a drawn picture that ends at the old edge: effect, picture, palette, uv, texels over which it fades out.
FADES = ((267, 0x00, 0x00, (408, 0, 104, 128), 40),)

B32 = [0, 1, 4, 5, 16, 17, 20, 21, 2, 3, 6, 7, 18, 19, 22, 23, 8, 9, 12, 13, 24, 25, 28, 29, 10, 11, 14, 15, 26, 27,
       30, 31]
B4 = [0, 2, 8, 10, 1, 3, 9, 11, 4, 6, 12, 14, 5, 7, 13, 15, 16, 18, 24, 26, 17, 19, 25, 27, 20, 22, 28, 30, 21, 23,
      29, 31]
C32 = [0, 1, 4, 5, 8, 9, 12, 13, 2, 3, 6, 7, 10, 11, 14, 15]
CSM1 = (lambda i: (i & 0xE7) | ((i & 8) << 1) | ((i & 16) >> 1))(np.arange(256))


def texels8(w, h):
    """Byte of an 8-bit picture uploaded as PSMCT32 for each of its texels."""
    y, x = np.mgrid[0:h, 0:w]
    block = (y & ~15) * w + (x & ~15) * 2
    column = ((((y & ~3) >> 1) + (y & 1)) & 7) * w * 2 + ((x + (((y + 2) >> 2) & 1) * 4) & 7) * 4
    return block + column + ((y >> 1) & 1) + ((x >> 2) & 2)


def texels4(w, h):
    """The same for a 4-bit picture, in nibbles."""
    y, x = np.mgrid[0:16, 0:32]
    row = y % 4
    k = np.where((row >= 2) ^ (y // 4 & 1), x ^ 4, x) % 8
    cell = y // 4 * 128 + np.array([0, 16, 1, 17])[row] + x // 8 * 2 + (k & 1) * 8 + (k >> 1 & 1) * 32 + (k >> 2) * 64
    w32, h32 = w // 2, h // 4
    words = np.arange(w * h).reshape(h32, w32, 8)
    memory = np.zeros(w * h, int)
    for by in range(h32 // 8):
        for bx in range(w32 // 8):
            base = (by // 4 * max(1, w32 // 64) + bx // 8) * 16384 + B32[by % 4 * 8 + bx % 8] * 512
            for yy in range(8):
                for xx in range(8):
                    at = base + (yy // 2 * 16 + C32[yy % 2 * 8 + xx]) * 8
                    memory[at:at + 8] = words[by * 8 + yy, bx * 8 + xx]
    out = np.zeros((h, w), int)
    for by in range(h // 16):
        for bx in range(w // 32):
            base = (by // 8 * max(1, w // 128) + bx // 4) * 16384 + B4[by % 8 * 4 + bx % 4] * 512
            out[by * 16:by * 16 + 16, bx * 32:bx * 32 + 32] = memory[base + cell]
    return out


class Picture:
    """One TIM2 picture inside a texture record."""

    def __init__(self, record, at):
        self.size, clut, self.length, head, _, _, _, _, self.kind, self.w, self.h = struct.unpack_from(
            "<IIIHHBBBBHH", record, at)
        self.kind = {4: 4, 5: 8}[self.kind]
        self.record, self.at = record, at + head
        self.clut = np.frombuffer(bytes(record), np.uint8, clut, self.at + self.length).reshape(-1, 4)
        self.map = (texels4 if self.kind == 4 else texels8)(self.w, self.h)

    @cached_property
    def index(self):
        raw = np.frombuffer(bytes(self.record), np.uint8, self.length, self.at)
        if self.kind == 4:
            raw = np.stack([raw & 15, raw >> 4], 1).ravel()
        return raw[self.map]

    def write(self, x, y, values):
        """Store palette indices at (x, y); only the texels given change."""
        h, w = values.shape
        for at, value in zip(self.map[y:y + h, x:x + w].ravel(), values.ravel()):
            if self.kind == 4:
                byte = self.at + (at >> 1)
                self.record[byte] = self.record[byte] & (0x0F if at & 1 else 0xF0) | int(value) << (4 if at & 1 else 0)
            else:
                self.record[self.at + at] = int(value)
        self.index[y:y + h, x:x + w] = values


class Quad:
    """One quad: corners TL, TR, BR, BL of the texture; colours TL, TR, BL, BR."""
    __slots__ = ("head", "xy", "rgb", "uv", "end", "x0", "x1", "y0", "y1", "axis", "kind", "flat", "seg", "view",
                 "ext", "wide", "key", "turn")

    def __init__(self, raw):
        self.head, self.rgb, self.end = raw[:4], raw[20:36], raw[44:48]
        self.xy, self.uv = struct.unpack("<8h", raw[4:20]), struct.unpack("<4h", raw[36:44])
        x, y = self.xy[0::2], self.xy[1::2]
        self.x0, self.x1, self.y0, self.y1 = min(x), max(x), min(y), max(y)
        self.ext, self.wide, self.kind, self.turn = (0, 0), False, "art", None
        near = lambda a, b: abs(a - b) <= 2  # noqa: E731
        self.axis = (1 if near(x[0], x[3]) and near(x[1], x[2]) and near(y[0], y[1]) and near(y[2], y[3]) else
                     2 if near(x[0], x[1]) and near(x[2], x[3]) and near(y[0], y[3]) and near(y[1], y[2]) else 0)

    @property
    def picture(self):
        return self.end[3], self.end[2], self.uv


def pack(head, xy, rgb, uv, end):
    return head + struct.pack("<8h", *xy) + rgb + struct.pack("<4h", *uv) + end


def inside(xy, x, y):
    side = [(xy[(2 * i + 2) % 8] - xy[2 * i]) * (y - xy[2 * i + 1]) - (xy[(2 * i + 3) % 8] - xy[2 * i + 1]) * (
        x - xy[2 * i]) for i in range(4)]
    return min(side) >= -1 or max(side) <= 1


def solve(xy, across, x, y):
    """A point in a turned quad: its part of the way along the picture's rows (or columns), and across them."""
    a, b = (2, 6) if across else (6, 2)
    ex, ey, fx, fy = xy[a] - xy[0], xy[a + 1] - xy[1], xy[b] - xy[0], xy[b + 1] - xy[1]
    area = ex * fy - ey * fx
    if abs(area) < 64:
        return None
    x, y = x - xy[0], y - xy[1]
    return (x * fy - y * fx) / area, (ex * y - ey * x) / area


def wide_edge(view):
    """Where the picture must reach in 16:9 when `view` was the last visible unit."""
    return 1e4 if view >= 1e4 else min(WIDE, view * 4 / 3 + (3 if view >= HALF - 2 else 0))


def even_out(side, native, width=40):
    """Move the colours of a drawn side, whose first column is at the join, towards those of the picture beside it.

    Only the difference that holds over several rows counts, so lines stay as they are drawn.
    """
    a, b = side[:, :3].astype(float), native[:, :3].astype(float)  # the picture's alpha goes to 128
    solid = (a[..., 3].min(1) > 200) & (b[..., 3].min(1) > 100)
    if not solid.any():
        return side
    gap = (b[..., :3].mean(1) - a[..., :3].mean(1)) * solid[:, None]
    rows = np.exp(-((np.arange(len(a))[:, None] - np.arange(len(a))) / 4.) ** 2) * solid
    gap = (rows @ gap) / np.maximum(rows.sum(1), 1e-6)[:, None] * np.minimum(rows.sum(1), 1)[:, None]
    fade = np.maximum(0, 1 - np.arange(side.shape[1]) / width)
    out = side.astype(float)
    out[..., :3] = np.clip(out[..., :3] + gap[:, None] * fade[None, :, None], 0, 255)
    return out.round().astype(np.uint8)


class Effect:
    def __init__(self, number, chunk, drawings=None):
        self.number, self.options = number, OPTIONS.get(number, {})
        self.records = [bytearray(record) for record in records(chunk)]
        self.frames, self.offsets, quads = decode(bytes(self.records[1]))
        self.banks, at = [[], []], 2
        for bank in (0, 1):
            if self.records[0][0] >> bank & 1:
                record, place = self.records[at], 16
                for _ in range(struct.unpack_from("<H", record, 6)[0]):
                    self.banks[bank].append(Picture(record, place))
                    place += self.banks[bank][-1].size
                at += 1
        self.native = quads
        self.palettes, self.flats, self.texels = {}, {}, {}
        self.drawn, self.over = {}, {}
        runs = defaultdict(list)
        self.scene = [self.read_frame(quads[a:b], clock, runs)
                      for clock, (a, b) in enumerate(zip(self.offsets, self.offsets[1:self.frames + 1]))]
        self.away, steps = [], 0  # a window that waits beside the 4:3 screen slides on until 16:9 cannot show it either
        for quads in self.scene:
            waits = next((q for q in quads if q.kind == "mask" and HALF + 40 <= q.x0 < WIDE), None)
            steps = steps + 1 if waits else 0
            self.away.append((waits.seg, min(20 * steps, round(WIDE) + 4 - waits.x0)) if waits else (None, 0))
        self.figures = {q.uv for quads in self.scene for q in quads if q.end[0] == 0x44 and q.kind == "art" and not q.flat}
        for seen in runs.values():
            run = []
            for clock, quad in [*seen, (1 << 30, None)]:
                if run and (quad is None or clock - run[-1][0] > 1 or (
                        abs(quad.x0 - run[-1][1].x0) > 60 and abs(quad.x1 - run[-1][1].x1) > 60)):
                    self.plan(run)
                    run = []
                if quad is not None:
                    run.append((clock, quad))
        if drawings:
            self.place_drawings(Path(drawings))

    # Textures

    def picture(self, end):
        return self.banks[(end[3] & 3) ^ 1][end[3] >> 2]

    def palette(self, end):
        key = (end[3] & 3) ^ 1, end[2]
        if key not in self.palettes:
            bank, (number, part) = self.banks[key[0]], (end[2] & 7, end[2] >> 3)
            clut = bank[0].clut[number * 256:number * 256 + 256]
            if not len(clut):
                clut = bank[number].clut if number < len(bank) and len(bank[number].clut) else bank[0].clut
            if bank[0].kind == 4:
                full = np.zeros((512, 4), np.uint8)
                full[:len(clut)] = clut
                colors = full[CSM1 + part // 16 * 256][part % 16 * 16:part % 16 * 16 + 16]
            else:
                colors = clut[CSM1]
            self.palettes[key] = colors
        return self.palettes[key]

    def image(self, end, uv):
        """RGBA texels of a texture rectangle."""
        key = end[2:], uv
        if key not in self.texels:
            u, v, w, h = uv
            self.texels[key] = self.palette(end)[self.picture(end).index[v:v + max(h, 1), u:u + max(w, 1)]]
        return self.texels[key]

    def is_flat(self, quad):
        """Nothing changes along the screen's X."""
        if quad.head[0] & 4:
            return True
        key = quad.end, quad.uv, quad.axis == 2
        if key not in self.flats:
            image = self.image(quad.end, quad.uv).astype(int)
            self.flats[key] = not image.size or np.ptp(image, axis=0 if quad.axis == 2 else 1).max() <= 6
        return self.flats[key]

    def has_outline(self, quad):
        """A mask in the shape of a ball or a star: nothing at its four corners."""
        if quad.flat:
            return False
        alpha = self.image(quad.end, quad.uv)[..., 3]
        return bool(alpha.size) and max(alpha[0, 0], alpha[0, -1], alpha[-1, 0], alpha[-1, -1]) < 16

    def edge_alpha(self, quad, side):
        """Mean alpha in percent of the outer texels: 0 if the picture ends by itself."""
        image = self.image(quad.end, quad.uv)[..., 3]
        if not image.size:
            return 0
        if quad.axis == 2:
            image = image.T
        rising = quad.xy[2] > quad.xy[0] if quad.axis == 1 else quad.xy[6] > quad.xy[0]
        last = (side == 1) == (rising != bool(quad.head[0] & (64 if quad.axis == 1 else 32)))
        return image[:, -2:].mean() * 100 / 128 if last else image[:, :2].mean() * 100 / 128

    # Layers

    def read_frame(self, raws, clock, runs):
        quads, frames, count = [], [], defaultdict(int)
        seg, view, state, fresh = 0, (HALF, HALF), None, True
        masked = [raw[0] >> 4 & 1 and not raw[1] & 7 for raw in raws]
        first, last = self.options.get("inset", (0, 0))
        for i, raw in enumerate(raws):
            quad = Quad(raw)
            head = quad.head
            quad.flat = self.is_flat(quad)
            if head[1] & 7:
                quad.kind = "map"  # placed by the map camera
            elif not head[0] & 8:
                quad.kind, seg, view, state, fresh = "clear", seg + 1, (HALF, HALF), "open", True
            elif state == "open" and not head[0] & 16 and any(masked[i + 1:i + 4]):
                if self.has_outline(quad) or first <= clock < last:
                    quad.kind, view = "mask", (1e4, 1e4)
                else:
                    quad.kind = "frame"
                    frames.append((quad.x0, quad.x1, quad.y0, quad.y1))
                    if view[0] < 1e4:
                        view = (-quad.x0, quad.x1) if fresh else (max(view[0], -quad.x0), max(view[1], quad.x1))
                fresh = False
            elif head[0] & 16:
                state = "used"
            elif quad.flat and quad.axis and any(
                    x1 < HALF - 2 and abs(quad.x0 - x0) <= 2 and abs(quad.x1 - x1) <= 2 and quad.y0 >= y0 - 2
                    and quad.y1 <= y1 + 2 for x0, x1, y0, y1 in frames):
                quad.kind = "frame"  # a flash laid exactly over a frame
            quad.seg = seg
            quad.view = (tuple(HALF if HALF - 2 <= v < 1e4 else v for v in view)
                         if quad.kind == "frame" or head[0] & 16 else (HALF, HALF))
            key = head[0], head[1] & 7, quad.uv, quad.end
            quad.key = *key, count[key], quad.kind
            count[key] += 1
            quads.append(quad)
            runs[quad.key].append((clock, quad))
        bars = [(i, q) for i, q in enumerate(quads) if q.kind == "art" and q.axis and q.flat and not q.head[0] & 16
                and (q.end[0] == 0x42 or not any(q.rgb[k] for k in range(16) if k % 4 != 3))
                and (q.x0 >= 150 and q.x1 >= HALF - 2 or q.x1 <= -150 and q.x0 <= 2 - HALF)]
        if len(bars) >= 2 and "shades" not in self.options:
            inner = max(min(abs(q.x0), abs(q.x1)) for _, q in bars)
            for i, quad in enumerate(quads):
                if any(quad is bar for _, bar in bars):
                    runs[quad.key].remove((clock, quad))
                    quad.kind = "frame"
                    quad.key = *quad.key[:-1], "bar"
                    runs[quad.key].append((clock, quad))
                elif quad.kind == "art" and quad.view == (HALF, HALF) and i < max(k for k, _ in bars):
                    quad.view = inner, inner
        return quads

    def joined(self, clock, quad, side):
        """The next part of a picture in several pieces goes on at this side."""
        if quad.flat:
            return False
        x = quad.x1 if side else quad.x0
        for other in self.scene[clock]:
            if (other is quad or other.seg != quad.seg or (other.head[0] ^ quad.head[0]) & 1 or other.kind != "art"
                    or other.flat):
                continue
            if (abs((other.x0 if side else other.x1) - x) <= 8
                    and min(other.y1, quad.y1) - max(other.y0, quad.y0) > .3 * (quad.y1 - quad.y0)
                    and (other.x1 > quad.x1 + 8 if side else other.x0 < quad.x0 - 8)):
                return True
        return False

    def plan(self, run):
        """Decide for a layer as long as it is shown, so that it does not jump."""
        sample = run[0][1]
        if sample.kind == "frame":
            for _, quad in run:
                quad.wide = True
        if sample.kind != "art" or sample.uv in self.options.get("keep", ()):
            return
        if sample.uv in self.options.get("wide", ()):
            for _, quad in run:
                quad.wide = True
            return
        if (not sample.flat and sample.uv not in self.options.get("spread", ())
                and (sample.end[0] == 0x44 or sample.uv in self.figures)
                and (any(not q.axis for _, q in run) or self.options.get("padded"))):
            self.plan_turned(run)
            return
        need = [0, 0]
        for clock, quad in run:
            if quad.view[0] >= 1e4:
                continue
            for side, view, edge in zip((0, 1), quad.view, map(wide_edge, quad.view)):
                if quad.axis:
                    if quad.y1 < -112 or quad.y0 > 112 or not quad.flat and (
                            quad.y1 - quad.y0 < 24 and quad.x1 - quad.x0 < 400 or quad.x1 - quad.x0 < 100):
                        continue
                    reach, other = (quad.x1, -quad.x0) if side else (-quad.x0, quad.x1)
                    if view - 3 <= reach < edge and -other < view and not self.joined(clock, quad, side):
                        need[side] = max(need[side], edge - reach)
                elif any(inside(quad.xy, (view - 1) * (2 * side - 1), y)
                         and not inside(quad.xy, (edge - 1) * (2 * side - 1), y) for y in (-100, -50, 0, 50, 100)):
                    if "round" in self.options and self.has_outline(quad):
                        return
                    for _, each in run:
                        each.wide = True
                    return
        if sample.axis and not sample.flat:
            need = [n if n and self.edge_alpha(sample, side) >= self.options.get("edge", 20) else 0
                    for side, n in enumerate(need)]
        if any(need):
            for _, quad in run:
                if quad.view[0] < 1e4:
                    left, right = map(wide_edge, quad.view)
                    quad.ext = tuple(math.ceil(min(n, gap)) + 1 if n and gap > 0 else 0
                                     for n, gap in zip(need, (left + quad.x0, right - quad.x1)))

    def cuts(self, quad, across):
        """Empty texels behind a straight cut at the first and the last column (row); None: the picture ends by itself."""
        alpha = self.image(quad.end, quad.uv)[..., 3]
        alpha = (alpha if across else alpha.T) * (100 / 128)
        if not alpha.size:
            return None, None
        if quad.head[0] & (64 if across else 32):
            alpha = alpha[:, ::-1]
        out = []
        for side in (alpha, alpha[:, ::-1]):
            out.append(0 if side[:, :2].mean() >= self.options.get("edge", 20) else None if "padded" not in self.options else next(
                (k for k in range(1, min(12, side.shape[1] // 4))
                 if ((side[:, k] >= 80) & (side[:, max(0, k - 2)] <= 30)).mean() >= .15), None))
        return out

    def plan_turned(self, run):
        """A picture that turns keeps its proportions too: where the field cut it, it goes on along its own rows."""
        largest = max(run, key=lambda item: item[1].x1 - item[1].x0)[1].xy
        across = abs(largest[2] - largest[0]) >= abs(largest[6] - largest[0])
        cuts, texels = self.cuts(run[0][1], across), max(1, run[0][1].uv[2 if across else 3])
        ends = [(cuts[0] or 0) / texels, 1 - (cuts[1] or 0) / texels]
        need, gaps = [0, 0], []
        for clock, quad in run:
            gap = [0, 0]
            gaps.append(gap)
            if quad.view[0] >= 1e4 or quad.x1 - quad.x0 < 100 or quad.y1 - quad.y0 < 24:
                continue
            rising = quad.xy[2 if across else 6] > quad.xy[0]
            others = [o for o in self.scene[clock] if o.seg == quad.seg and o.kind == "art" and o.end[0] == 0x44
                      and not o.flat and o.picture != quad.picture and (o.head[0] ^ quad.head[0]) & 1 == 0]
            for side, view in enumerate(quad.view):
                edge, sign = wide_edge(view) - 1, 2 * side - 1
                last = (side == 1) == rising
                if cuts[last] is None:
                    continue
                for y in range(-108, 112, 12):
                    near = solve(quad.xy, across, sign * (view - 2), y)
                    far = solve(quad.xy, across, sign * edge, y)
                    if not far or not 0 <= far[1] <= 1:
                        continue
                    beyond = far[0] - ends[1] if last else ends[0] - far[0]
                    gap[last] = max(gap[last], beyond)
                    if (beyond > 0 and ends[0] <= near[0] <= ends[1] and 0 <= near[1] <= 1
                            and not any(inside(o.xy, sign * edge, y) and not inside(o.xy, sign * (view - 40), y)
                                        for o in others)):  # no other piece that goes on from here
                        need[last] = max(need[last], beyond)
        for (_, quad), gap in zip(run, gaps):
            ext = [min(n, g, 2) for n, g in zip(need, gap)]
            quad.turn = (across, *ext, *ends) if any(ext) else None

    # Drawn sides

    def sides_needed(self, picture):
        """Texels missing at both sides of a picture, and its first and last visible row."""
        most, rows = [0, 0], [picture[2][3], 0]
        for quads in self.scene:
            for quad in quads:
                if quad.picture == picture and quad.axis == 1 and any(quad.ext):
                    width, height = quad.uv[2:]
                    scale = (quad.x1 - quad.x0) / width
                    for side, ext in enumerate(quad.ext):
                        inner = side ^ self.mirrored(quad)
                        most[inner] = max(most[inner], math.ceil(ext / scale) if ext else 0)
                    step = (quad.y1 - quad.y0) / height
                    top, bottom = (max(-112, quad.y0) - quad.y0) / step, (min(112, quad.y1) - quad.y0) / step
                    if self.flipped(quad):
                        top, bottom = height - bottom, height - top
                    rows = [min(rows[0], math.floor(top)), max(rows[1], math.ceil(bottom))]
        return most, rows

    @staticmethod
    def mirrored(quad):
        return bool(quad.head[0] & 64) != (quad.xy[2] < quad.xy[0])

    @staticmethod
    def flipped(quad):
        return bool(quad.head[0] & 32) != (quad.xy[7] < quad.xy[1])

    def canvas(self, picture):
        """Texels to add at each side of the canvas a picture is drawn on."""
        return max(self.sides_needed(picture)[0]) + 2

    @staticmethod
    def room(used, w, h):
        """A free place for w x h texels."""
        if used.shape[0] < h or used.shape[1] < w:
            return None
        total = np.pad(used.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        places = np.argwhere(total[h:, w:] - total[:-h, w:] - total[h:, :-w] + total[:-h, :-w] == 0)
        return (int(places[0][1]), int(places[0][0])) if len(places) else None

    def place_drawings(self, folder):
        """Take over the sides of ART for which `folder` has a file `effect-name.png`.

        The file shows the whole picture with its new sides, in any size with the
        proportions of the canvas. Its middle is ignored: the disc's texels stay.
        """
        from PIL import Image

        used = {}
        for raw in self.native:
            quad = Quad(raw)
            if not quad.head[0] & 4:
                picture = self.picture(quad.end)
                area = used.setdefault(id(picture), np.zeros((picture.h, picture.w), np.int32))
                u, v, w, h = quad.uv
                area[max(0, v - 1):v + h + 1, max(0, u - 1):u + w + 1] = 1
        for effect, name, picture, palette, uv in ART:
            path = folder / f"{effect}-{name}.png"
            if effect != self.number or not path.exists():
                continue
            end = bytes((0x44, 0x80, palette, picture))
            key = picture, palette, uv
            (left, right), rows = self.sides_needed(key)
            extra = self.canvas(key)
            image = Image.open(path).convert("RGBA").resize((uv[2] + 2 * extra, uv[3]), Image.Resampling.LANCZOS)
            image = np.asarray(image)
            if ((image[..., 0] > 240) & (image[..., 1] < 16) & (image[..., 2] > 240)).mean() > .01:
                raise ValueError(f"{path.name}: magenta areas are not drawn yet")
            shown = np.hstack([image[:, extra - left:extra], image[:, image.shape[1] - extra:][:, :right]])
            if (shown[..., 3] < 32).mean() > .01 and self.palette(end)[:, 3].min() >= 32:
                self.make_clear(end, uv)
            parts = [image[:, extra - left:extra] if left else None, image[:, -extra:][:, :right] if right else None]
            if (effect, name) in EVEN:
                native = self.image(end, uv)
                parts = [None if left == 0 else even_out(parts[0][:, ::-1], native)[:, ::-1],
                         None if right == 0 else even_out(parts[1], native[:, ::-1])]
            sides = [None if part is None else self.match(part, end) for part in parts]
            self.store(key, end, sides, rows, used)
            for number, pic, pal, over, base, outline in OVER:
                if (number, base) != (effect, name):
                    continue
                if not outline:
                    self.over[pic, pal, over] = None
                    continue
                place = bytes((0x44, 0x80, pal, pic))
                u, v, w, h = over
                cells = self.picture(place).index[v:v + h, u:u + w]
                solid = self.palette(place)[cells][..., 3] > 64
                full, empty = np.bincount(cells[solid]).argmax(), np.bincount(cells[~solid]).argmax()
                masks = [None if side is None else np.where(self.palette(end)[side][..., 3] > 64, full, empty)
                         for side in sides]
                self.store((pic, pal, over), place, masks, rows, used)
        for effect, picture, palette, (u, v, w, h), width in FADES:
            if effect == self.number and self.drawn:
                end = bytes((0x48, 0x80, palette, picture))
                strip = self.palette(end)[self.picture(end).index[v:v + h, u:u + width]].astype(int)
                strip = strip * np.linspace(0, 1, width)[None, :, None]
                colors = self.palette(end).astype(int)
                near = ((strip.reshape(-1, 1, 4) - colors) ** 2).sum(2).argmin(1).reshape(h, width)
                self.picture(end).write(u, v, near)
        self.texels.clear()

    def make_clear(self, end, uv):
        """Free the palette entry that is missed least (its texels take the nearest colour) for full transparency."""
        picture, (u, v, w, h) = self.picture(end), uv
        bank, number = self.banks[(end[3] & 3) ^ 1], end[2] & 7
        if bank[0].kind != 8 or len(bank[0].clut) < 256 * (number + 1):
            raise ValueError(f"effect {self.number}: no palette entry can be made transparent")
        colors = self.palette(end).astype(int)
        far = ((colors[:, None] - colors) ** 2).sum(2) + np.eye(256, dtype=int) * (1 << 20)
        cells = picture.index[v:v + h, u:u + w].copy()
        entry = (far.min(1) * np.bincount(cells.ravel(), minlength=256)).argmin()
        cells[cells == entry] = far[entry].argmin()
        picture.write(u, v, cells)
        at = bank[0].at + bank[0].length + 4 * (256 * number + int(CSM1[entry]))
        bank[0].record[at:at + 4] = bytes(4)
        bank[0].clut = bank[0].clut.copy()
        bank[0].clut[256 * number + CSM1[entry]] = 0
        self.palettes.clear()
        self.texels.clear()

    def match(self, part, end):
        """Nearest palette entries; alpha counts as much as the colours."""
        colors = self.palette(end).astype(int)
        part = part.astype(int).copy()
        part[..., 3] = (part[..., 3] * 128 + 127) // 255
        part[part[..., 3] < 8] = 0
        flat = part.reshape(-1, 4)
        return np.concatenate([((flat[i:i + 4096, None] - colors) ** 2).sum(2).argmin(1)
                               for i in range(0, len(flat), 4096)]).reshape(part.shape[:2])

    def store(self, key, end, sides, rows, used):
        """Put the sides into free texels, if need be at half or a third of their width."""
        for shrink in (1, 2, 3):
            areas = {at: area.copy() for at, area in used.items()}
            fitted = self.fit(key, end, sides, rows, areas, shrink)
            if fitted:
                break
        else:
            raise ValueError(f"effect {self.number}: no room for the sides of {key}")
        used.update(areas)
        self.drawn[key] = [[], []]
        for side, picture, data, place in fitted:
            picture.write(place[1] - 1, place[2] - 1, data)
            self.drawn[key][side].append(place)

    def fit(self, key, end, sides, rows, used, shrink):
        """Places with a border of one texel, so that filtering finds the neighbours of each piece."""
        u, v, w, h = key[2]
        cells, bank = self.picture(end).index[v:v + h, u:u + w].copy(), self.banks[(end[3] & 3) ^ 1]
        order = sorted(range(len(bank)), key=lambda i: i != end[3] >> 2)
        places = []
        for side, part in enumerate(sides):
            if part is None:
                continue
            part = part[:, (shrink - 1) // 2::shrink] if side else part[:, ::-1][:, (shrink - 1) // 2::shrink][:, ::-1]
            full = (np.hstack([part[:, :1], part, cells[:, :1]]) if side == 0 else
                    np.hstack([cells[:, -1:], part, part[:, -1:]]))
            full = np.pad(full, ((1, 1), (0, 0)), mode="edge")
            todo = [tuple(rows)]
            while todo:
                first, last = todo.pop(0)
                piece, at = full[first:last + 2], None
                for number in order:
                    free = used.setdefault(id(bank[number]), np.zeros((bank[number].h, bank[number].w), np.int32))
                    for turned in (False, True):
                        data = piece.T if turned else piece
                        at = self.room(free, data.shape[1], data.shape[0])
                        if at:
                            break
                    if at:
                        break
                if not at:
                    if last - first < 16:
                        return None
                    middle = (first + last) // 2
                    todo = [(first, middle), (middle, last), *todo]
                    continue
                free[at[1]:at[1] + data.shape[0], at[0]:at[0] + data.shape[1]] = 1
                places.append((side, bank[number], data, (number << 2 | end[3] & 3, at[0] + 1, at[1] + 1, part.shape[1],
                                                          first, last, turned, shrink)))
        return places

    def drawn_sides(self, quad, places):
        out = []
        height = quad.uv[3]
        scale = (quad.x1 - quad.x0) / quad.uv[2]
        mirrored, flipped = self.mirrored(quad), self.flipped(quad)
        colors = [quad.rgb[4 * i:4 * i + 4] for i in range(4)]
        for side, ext in enumerate(quad.ext):
            if not ext:
                continue
            inner = side ^ mirrored
            right = side ^ (quad.xy[2] < quad.xy[0])
            up, down = colors[right], colors[2 + right]  # at the top and the bottom of the screen
            if quad.xy[7] < quad.xy[1]:
                up, down = down, up
            for number, left, top, width, first, last, turned, shrink in places[inner]:
                n = min(width, math.ceil(ext / scale / shrink))
                skip = 0 if inner else width - n  # the texels next to the picture
                near = quad.x1 if side else quad.x0
                far = round(near + n * shrink * scale * (2 * side - 1))
                a, b = sorted((near, far), reverse=mirrored)  # screen X of the first and the last column
                y, z = (((height - t if flipped else t) / height) for t in (first, last))
                tint = [bytes(round(m + (k - m) * t) for m, k in zip(up, down)) for t in (y, z)]
                y, z = (round(quad.y0 + (quad.y1 - quad.y0) * t) for t in (y, z))
                if turned:
                    xy, uv = (a, y, a, z, b, z, b, y), (left, top + skip, last - first, n)
                    rgb = tint[0] + tint[1] + tint[0] + tint[1]
                else:
                    xy, uv = (a, y, b, y, b, z, a, z), (left + skip, top, n, last - first)
                    rgb = tint[0] + tint[0] + tint[1] + tint[1]
                out.append(pack(bytes((quad.head[0] & ~0x60, *quad.head[1:])), xy, rgb, uv,
                                quad.end[:3] + bytes((number,))))
        return out

    # Output

    def bend(self, quad):
        """How X moves when the outer strips of a quad are drawn wider."""
        left, right = quad.ext
        if not left and not right:
            return None
        width = quad.x1 - quad.x0
        a = min(1.6 * left, width * (.5 if right else .9))
        b = min(1.6 * right, width * (.5 if left else .9))
        most = self.options.get("strip", {}).get(quad.uv, width)
        a, b = min(a, most), min(b, most)
        return quad.x0, quad.x0 + a, quad.x1 - b, quad.x1, left, right

    def split(self, quad, bend):
        """Cut an upright quad at whole texels next to the bends and move the parts."""
        x0, inner, outer, x1, left, right = bend

        def moved(x):
            if left and x < inner:
                return inner - (inner - x) * (inner - x0 + left) / (inner - x0)
            if right and x > outer:
                return outer + (x - outer) * (x1 - outer + right) / (x1 - outer)
            return x

        xy, (u, v, w, h), across = quad.xy, quad.uv, quad.axis == 1
        texels = w if across else h
        flip = bool(quad.head[0] & (64 if across else 32))
        start = (xy[0] + (xy[6] if across else xy[2])) / 2
        stop = ((xy[2] if across else xy[6]) + xy[4]) / 2
        cuts, reach = [0], 1 if quad.uv in self.options.get("strip", ()) else 7
        for at, used in sorted(((inner, left), (outer, right)), key=lambda p: p[0] if stop > start else -p[0]):
            if not used or stop == start or texels < 2:
                continue
            exact = (at - start) / (stop - start) * texels
            if 1 < exact < texels - 1:
                def off(k):  # prefer a texel that lies on a whole unit
                    x = start + (stop - start) * k / texels
                    gap = abs(x - round(x))
                    return gap > .02, gap * 4 + abs(k - exact) * .05
                best = min(range(max(1, int(exact) + 1 - reach), min(texels - 1, int(exact) + reach) + 1), key=off)
                if best > cuts[-1]:
                    cuts.append(best)
        if texels > cuts[-1]:
            cuts.append(texels)
        if len(cuts) < 2:
            cuts = [0, max(texels, 1)]
        total, out = cuts[-1], []
        colors = [quad.rgb[4 * i:4 * i + 4] for i in (0, 1, 3, 2)]  # by corner
        for a, b in zip(cuts, cuts[1:]):
            corners, tint = [0] * 8, [b""] * 4
            for p, r in ((0, 1), (3, 2)) if across else ((0, 3), (1, 2)):
                for part, corner in ((a / total, p), (b / total, r)):
                    corners[2 * corner] = round(moved(xy[2 * p] + (xy[2 * r] - xy[2 * p]) * part))
                    corners[2 * corner + 1] = round(xy[2 * p + 1] + (xy[2 * r + 1] - xy[2 * p + 1]) * part)
                    tint[corner] = bytes(round(m + (n - m) * part) for m, n in zip(colors[p], colors[r]))
            first, last = (total - b, total - a) if flip else (a, b)
            uv = quad.uv if not texels else (u + first, v, last - first, h) if across else (u, v + first, w, last - first)
            out.append(pack(quad.head, corners, b"".join(tint[i] for i in (0, 1, 3, 2)), uv, quad.end))
        return out

    def split_turned(self, quad):
        """Draw the outer strips of a turned quad longer, along its rows or columns."""
        across, left, right, start, stop = quad.turn
        xy, (u, v, w, h) = quad.xy, quad.uv
        texels = w if across else h
        flip = bool(quad.head[0] & (64 if across else 32))
        first, last = round(start * texels) if left else 0, round(stop * texels) if right else texels
        size = last - first
        at = [(first, first / texels - left)]
        if left:
            a = first + min(size - 1, max(1, round(texels * min(1.6 * left, .45 if right else .9))))
            at.append((a, a / texels))
        if right:
            b = last - min(size - 1, max(1, round(texels * min(1.6 * right, .45 if left else .9))))
            at.append((b, b / texels))
        at.append((last, last / texels + right))
        ends = ((0, 1), (3, 2)) if across else ((0, 3), (1, 2))
        colors, out = [quad.rgb[4 * i:4 * i + 4] for i in (0, 1, 3, 2)], []
        for (first, near), (last, far) in zip(at, at[1:]):
            if first >= last:
                continue
            corners, tint = [0] * 8, [b""] * 4
            for p, r in ends:
                for place, texel, corner in ((near, first, p), (far, last, r)):
                    for k in (0, 1):
                        corners[2 * corner + k] = round(xy[2 * p + k] + (xy[2 * r + k] - xy[2 * p + k]) * place)
                    tint[corner] = bytes(round(m + (n - m) * texel / texels) for m, n in zip(colors[p], colors[r]))
            first, last = (texels - last, texels - first) if flip else (first, last)
            uv = (u + first, v, last - first, h) if across else (u, v + first, w, last - first)
            out.append(pack(quad.head, corners, b"".join(tint[i] for i in (0, 1, 3, 2)), uv, quad.end))
        return out

    def wide_frame(self, clock):
        out, bent = [], []
        away, by = self.away[clock]
        # Pictures behind a full-width mask are uncovered only while they move: a unit that has left the 4:3 screen waits there.
        beyond = any(q.view[0] >= 1e4 and q.flat and q.kind == "art" and q.end[0] == 0x48 and not q.axis
                     and q.x1 - q.x0 > 3 * HALF and max(q.rgb[k] * q.rgb[k // 4 * 4 + 3] for k in range(16) if k % 4 != 3)
                     for q in self.scene[clock])
        for quad in self.scene[clock]:
            xy = list(quad.xy)
            if (beyond and (quad.kind in ("clear", "mask") or quad.view[0] >= 1e4 and quad.flat and quad.kind == "art")
                    and quad.axis and quad.x0 <= 2 - HALF and quad.x1 >= HALF - 2):  # covers the whole screen
                xy[::2] = (round(x * 4 / 3) for x in xy[::2])
            elif quad.seg == away and (quad.kind in ("clear", "mask") or quad.head[0] & 16):
                out.append(pack(quad.head, [x + by if i % 2 == 0 else x for i, x in enumerate(xy)], quad.rgb, quad.uv,
                                quad.end))
                continue
            if quad.turn:
                out += self.split_turned(quad)
                continue
            if quad.wide:
                xy[::2] = (max(-2000, min(2000, round(x * 4 / 3))) for x in xy[::2])
            elif quad.kind == "art" and quad.axis:
                places = self.drawn.get(quad.picture) if quad.axis == 1 else None
                if places:
                    out += [pack(quad.head, xy, quad.rgb, quad.uv, quad.end), *self.drawn_sides(quad, places)]
                    continue
                bend = None if quad.picture in self.over else self.bend(quad)
                if bend and quad.flat:
                    left, right = quad.ext
                    xy[::2] = (x - left if abs(x - quad.x0) < abs(x - quad.x1) else x + right for x in xy[::2])
                elif quad.head[0] & 1:
                    if bend:
                        bent.append((quad, bend))
                    else:  # a detail laid on a picture goes with it
                        for base, at in reversed(bent):
                            if (base.seg == quad.seg and quad.x0 >= base.x0 - 2 and quad.x1 <= base.x1 + 2
                                    and quad.y0 >= base.y0 - 2 and quad.y1 <= base.y1 + 2
                                    and (at[4] and quad.x0 < at[1] or at[5] and quad.x1 > at[2])):
                                bend = at
                                break
                if bend and not quad.flat:
                    out += self.split(quad, bend)
                    continue
            out.append(pack(quad.head, xy, quad.rgb, quad.uv, quad.end))
        return out

    def wide_chunk(self):
        """The decoded chunk for 16:9; every record but the animation and drawn textures is unchanged."""
        frames = [self.wide_frame(clock) for clock in range(self.frames)]
        if max(map(len, frames)) > 256:
            raise ValueError(f"effect {self.number}: too many quads in a frame")
        source = self.records[1]
        return _pack_records([bytes(self.records[0]), encode_animation(frames, source),
                              *map(bytes, self.records[2:])])


def _wide(task):
    number, chunk, drawings = task
    decoded = Effect(number, decode_production(chunk).output, drawings).wide_chunk()
    packed = encode(decoded, strategy="rust-fit")
    if decode_production(packed).output != decoded:
        raise ValueError(f"effect {number}: the packed chunk does not read back")
    return packed, len(decoded)


def wide_archive(archive, offsets, drawings=DRAWINGS):
    """What goes behind `archive`: the 16:9 chunks, and for each (effect, offset, size, decoded size)."""
    tasks = [(n, archive[offsets[n]:offsets[n + 1]], drawings) for n in EFFECTS]
    out, table = bytearray(), []
    for number, (packed, size) in zip(EFFECTS, map_processes(_wide, tasks, workers=8)):
        out += bytes(-(len(archive) + len(out)) % 16)
        table.append((number, len(archive) + len(out), len(packed), size))
        out += packed
    return bytes(out), table


def encode_animation(frames, source):
    """Record 1 with the four tables (colours, UV, head, end) that the native drawing code reads."""
    flags = source[3]
    if flags & 0x1D != 0x1D:
        raise ValueError("unexpected animation layout")
    frames_total = struct.unpack_from("<I", source)[0] & 0xFFFFFF
    offsets, tables, body = [], [{}, {}, {}, {}], bytearray()
    for quads in frames:
        offsets.append(len(body) // 24)
        for raw in quads:
            parts = raw[20:36], raw[36:44], raw[:4], raw[44:48]
            rgb, uv, head, end = (table.setdefault(part, len(table)) for table, part in zip(tables, parts))
            body += struct.pack("<H", head) + raw[4:20] + struct.pack("<3H", rgb, uv, end)
    count = len(body) // 24
    offsets += [count, 0xFFFF]
    if count >= 0xFFFF or max(map(len, tables)) > 0x10000:
        raise ValueError("animation exceeds its 16-bit offsets")
    out = bytearray(20 + 2 * len(offsets)) + body
    places = []
    for table in tables:
        places.append(len(out))
        out += b"".join(table)
    struct.pack_into("<5I", out, 0, frames_total | flags << 24, *places)
    struct.pack_into(f"<{len(offsets)}H", out, 20, *offsets)
    return bytes(out)
