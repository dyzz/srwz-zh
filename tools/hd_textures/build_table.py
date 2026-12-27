"""List every texture rectangle the battles, portraits and menus draw under the name PCSX2 >= 2.0
and ARMSX2 give it, beside the whole texture older versions named and the place in it.

    python3 build_table.py TABLE.tsv.gz [--disc ISO ...]

Reads the three Japanese discs in build/iso/sources, and further (translated) ones.
Needs numpy and xxhash. No emulator and no HD pack: the rectangles follow the
byte-matched drawing code in decomp/sp/matching/battle.
  blend_key.c    rectangles between two keys (b bit 5)
  emit_sprite.c  rectangle -> CLAMP, palette bank = m[2] & 7, CSA = m[2] >> 3
  bind_texture.c palette banks: 1,024 bytes each from the first picture's
  emit_mesh.c    background tiles; those cut by the scroll are not listed
Menu letters come from KURODATA/KVMDATA.BIN, their rectangles from KVPDATA.BIN.
The animations in EFF/VEFF2DX.BIN have no decompiled code behind them: see effect_rects.
The hashes follow GSTextureCache.cpp of the emulators: see region_hash.
The large portraits come from DATA/VT1.BIN. After a stage is cleared the
intermission reads the last dialogue portrait behind its picture; the names
listed are those after loading a save.
A name is listed more than once when several whole textures hold the same part.
"""

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import hashlib
from multiprocessing import Pool
import os
from pathlib import Path
import sys

os.environ["SRWZ_EDITION"] = "original"  # BEST has the same member counts; Special Disc: see use()
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / p) for p in ("tools", "docs/battle-wide-re1", "decomp/sp/matching")]

import numpy as np  # noqa: E402
import xxhash  # noqa: E402
import script_assets as A  # noqa: E402
import tbg  # noqa: E402
from extract_vt1_portraits import PROFILES, read_words  # noqa: E402
from srwz.codec import decode_production  # noqa: E402
from srwz.iso9660 import member_map, scan_iso9660  # noqa: E402
from srwz.psmt4 import _stored_location  # noqa: E402
from srwz.tim2 import parse_tim2  # noqa: E402
from srwz.tim2_writeback import _csm1_palette_offset, _psmt8_stored_offset  # noqa: E402

SOURCES = ROOT / "build/iso/sources"
FOLDER = {"TCI": "BAC", "TICI": "BAC", "TBG": "maps", "TRICMN": "ui"}  # the others: BA
SCENARIO = 296  # chunk of EFF/VEFF2DX.BIN: scenario and mode select
CSM1 = np.array([_csm1_palette_offset(i) for i in range(256)])
BLOCK8 = np.array([[0, 1, 4, 5, 16, 17, 20, 21], [2, 3, 6, 7, 18, 19, 22, 23],
                   [8, 9, 12, 13, 24, 25, 28, 29], [10, 11, 14, 15, 26, 27, 30, 31]])
HEROES = 2279, 2309  # portraits of Setsuko and Rand on the load screen
# Names seen in the emulator, the same on the Japanese and the translated discs
# of both editions, for pictures whose 513x513 rectangle reads unknown memory
# behind them (new game: choosing the hero, entering the name).
NEW_GAME = {
    "a449ad5805b3bb2": ("2697f2b0b414522a", "c380cd08362936ff"),
    "645000d50f3a42a7": ("62cab0f4e50ca57c", "8ae6ea71567fad2b"),
    "e9fb59d144913145": ("b86db547d75880e",), "878c3950eb81f304": ("391e37eced15af9f",),
    "d249004e0f18967b": ("49d085b90e2389f0",), "daae973edb816c11": ("c28b675428c9072f",),
    "76fc5aa1c634492c": ("f47a5c7e3eea5c3e",), "ffb1f330fa2176b3": ("5ea7cd9ee5f50416",),
}
# Pictures drawn whole whose place on the disc is not known or not needed.
WHOLE_UI = """1a4709cce8680429-e9fb59d144913145-00006653 b7b9dda257434d98-878c3950eb81f304-00006653
c589b1b304eefb09-645000d50f3a42a7-00006653 dd26b6ab5d2b6931-ffb1f330fa2176b3-00006653
df97ee721201cf0-daae973edb816c11-00006653 e450858a9082e102-d249004e0f18967b-00006653
f4c08d23bdcce611-76fc5aa1c634492c-00006653 fe99b6ef2b13d416-a449ad5805b3bb2-00006653
348abb38caf4d4b0-d39dce73c5a902d4-00006693 f8a74f305c3ca40c-d39dce73c5a902d4-00006693
623e26cd62bf6be6-701f41c76c946e71-00005994 82edb0699704ebff-b0bf8f6cfdc9903b-00006253
894a0a48d762816-1a27af2bd3096fc4-00006253 aba467f45f5fd832-ca64475cce8ab68e-00006253
bdbaf71a1117124f-1f7d1c241f56aa1b-00006253 a7a5d859aa98d46f-dd6f85a4fff273e1-00006254
5e8e97643705e4d7-dd6f85a4fff273e1-00006254 5d73c3644e498ab0-9c303f37e7f59adf-00006253""".split()
# Title background of the Japanese discs. Ours have the version printed in it.
TITLE = "f8a74f305c3ca40c-d39dce73c5a902d4", "96a1bb783c2955fc-d39dce73c5a902d4-r640x448-00002693.png"
# The same for Special Disc: title, menus, library, battle viewer.
WHOLE_SPECIAL = """1bec060de2dc6e88-f2e79e35084c1e81-00006693 31ff4664aef7bcf6-76d286a5ac42229c-00006653
34e0edfa5ac900e9-e82d08d9fdcb5cef-00006653 39d84991831ae2a8-bf1c18ebe7c97438-00006693
3dd3571bd7587075-6fc66695d5a1bf44-00006693 49487e2cd2522c44-6a15f9304aaa5346-00006694
4c206743e0dbf458-1f7d1c241f56aa1b-00006253
52eff66ce39b2113-b0bf8f6cfdc9903b-00006253 717ba98d241552c5-9551d2378841baa8-00006254
78f55ddc5c31587b-477f642b00f5fe97-00006693 817f23029e03a789-3d5d4699e75c81bb-00006254
894a0a48d762816-72be74442fe89cac-00006253 8ed5786b95541a75-2cdd03b431356fe3-00006253
99ce4d0264bda408-a98836764282e08b-00006693 a79449ee26bcc8e7-f691a5cd67e30469-00006253
b988d3f19e71b977-a98836764282e08b-00006693 d6afc48964edc18b-57de52a048a9cb8c-00006693
f253ee6ed5eeacb1-6bfc5c2d8feb786f-00006254 f2c5892423f3440a-eb1bf60e7a6a120f-00006693
f680f55a744f3ef9-2bdfe8ea8f971f59-00006653""".split()
# Where the discs keep the pictures of the two lists above; full-screen backgrounds (整屏背景) are put
# together in video memory, so their hash is not that of a stored picture.
PLACES = {tex: place for place, found in {
    "KURODATA/KVMDATA.BIN 14": """1a4709cce8680429""",
    "整屏背景": """1bec060de2dc6e88 348abb38caf4d4b0 39d84991831ae2a8 3dd3571bd7587075 49487e2cd2522c44
        4a07cc1e84b3d001 6fe6771c5ab9bf6b 78f55ddc5c31587b 99ce4d0264bda408 b988d3f19e71b977
        bf8251c8590c84b6 d6afc48964edc18b f2c5892423f3440a f8a74f305c3ca40c""",
    "SP DATA/VT1.BIN 16": """31ff4664aef7bcf6""",
    "SP DATA/VT1.BIN 53": """34e0edfa5ac900e9""",
    "SP DATA/VT1.BIN 29": """4c206743e0dbf458 52eff66ce39b2113 a79449ee26bcc8e7""",
    "DATA/VT1.BIN 6": """5d73c3644e498ab0 5e8e97643705e4d7 717ba98d241552c5 82edb0699704ebff 894a0a48d762816 a7a5d859aa98d46f
        aba467f45f5fd832 bdbaf71a1117124f""",
    "DATA/NISVDATA.BIN 0": """658afc9d912a2d84""",
    "SP DATA/VT1.BIN 28": """817f23029e03a789 f253ee6ed5eeacb1""",
    "KURODATA/KVMDATA.BIN 15": """b7b9dda257434d98""",
    "KURODATA/KVMDATA.BIN 13": """c589b1b304eefb09""",
    "KURODATA/KVMDATA.BIN 19": """dd26b6ab5d2b6931""",
    "KURODATA/KVMDATA.BIN 17": """df97ee721201cf0""",
    "KURODATA/KVMDATA.BIN 16": """e450858a9082e102""",
    "KURODATA/KVMDATA.BIN 18": """f4c08d23bdcce611""",
    "SP DATA/HSFC.BIN 1": """f680f55a744f3ef9""",
    "KURODATA/KVMDATA.BIN 12": """fe99b6ef2b13d416""",
}.items() for tex in found.split()}
# Backgrounds of Special Disc drawn as a rectangle of 1024x512. Those a texel wider and
# higher read unknown memory behind the picture; the names are those seen.
PARTS_SPECIAL = {
    "4a07cc1e84b3d001-7d2e4438a66ba0c6-00006693": ("1251e28f599729eb-r641x449", "d52e78cec35963d3-r641x449"),
    "6fe6771c5ab9bf6b-7994b7cc9cf55b25-00006693": ("18d9c93236d64355-r641x449", "73a0a5c12ab3318a-r641x449"),
    "bf8251c8590c84b6-d4384337b231174b-00006693": ("1591dbca714071bc-r640x448",),
    "658afc9d912a2d84-2cdd03b431356fe3-00006213": ("8a344e380294371b-r257x257",),
}
# Cells of the menu pages that the program draws without a KVPDATA record: page, x, y, w, h.
DRAWN = ((2, 0, 0, 73, 17), (2, 142, 0, 25, 17), (2, 178, 0, 15, 17), (2, 57, 16, 15, 17), (2, 0, 32, 241, 169),
         (2, 15, 72, 25, 17), (2, 72, 72, 15, 17), (2, 0, 136, 241, 65), (2, 72, 160, 89, 25), (2, 160, 160, 81, 25),
         (2, 103, 184, 25, 17), (2, 195, 184, 15, 17), (4, 0, 48, 41, 17))
# The same for Special Disc, found by searching the pages for what the emulator dumped.
# The thin ones end a frame made of tiles; its size decides how much of a tile is left.
DRAWN_SPECIAL = (
    (0, 0, 224, 41, 32), (0, 32, 136, 25, 13), (0, 34, 9, 2, 9), (0, 121, 106, 15, 2), (0, 134, 60, 9, 9),
    (0, 144, 80, 5, 17), (0, 162, 178, 9, 1), (0, 167, 173, 1, 9), (0, 176, 56, 3, 25), (0, 207, 56, 4, 2),
    (0, 207, 56, 5, 2), (0, 207, 56, 5, 5), (0, 209, 33, 6, 5), (0, 237, 30, 3, 4), (0, 240, 24, 2, 33),
    (1, 0, 192, 25, 17), (1, 0, 208, 25, 2), (1, 0, 208, 25, 25), (1, 0, 232, 15, 23), (1, 0, 250, 15, 2),
    (1, 11, 232, 2, 23), (1, 14, 192, 3, 17), (1, 14, 208, 3, 25), (1, 16, 251, 15, 2), (1, 29, 232, 1, 19),
    (1, 29, 232, 1, 23), (1, 56, 240, 9, 16), (1, 61, 168, 1, 41), (1, 64, 168, 9, 17), (1, 64, 232, 17, 17),
    (1, 64, 248, 17, 7), (1, 68, 168, 1, 17), (1, 72, 24, 33, 57), (1, 72, 42, 33, 9), (1, 72, 80, 33, 33),
    (1, 88, 144, 2, 41), (1, 88, 144, 3, 41), (1, 88, 148, 5, 33), (1, 88, 232, 9, 17), (1, 96, 158, 17, 3),
    (1, 96, 159, 13, 2), (1, 96, 159, 17, 2), (1, 96, 159, 21, 2), (1, 104, 0, 41, 33), (1, 104, 32, 41, 3),
    (1, 104, 32, 41, 33), (1, 104, 64, 25, 17), (1, 104, 80, 25, 1), (1, 104, 80, 25, 17), (1, 104, 96, 25, 1),
    (1, 104, 96, 25, 17), (1, 110, 144, 3, 17), (1, 111, 144, 3, 13), (1, 111, 144, 3, 17), (1, 111, 144, 3, 21),
    (1, 120, 15, 9, 9), (1, 120, 32, 9, 33), (1, 120, 64, 1, 17), (1, 128, 64, 25, 17), (1, 128, 80, 25, 1),
    (1, 128, 80, 25, 17), (1, 128, 96, 1, 17), (1, 128, 96, 25, 1), (1, 128, 96, 25, 17), (1, 144, 0, 3, 33),
    (1, 144, 0, 9, 33), (1, 144, 224, 15, 15), (1, 144, 232, 15, 5), (1, 150, 248, 1, 8), (1, 152, 0, 3, 33),
    (1, 152, 0, 25, 33), (1, 152, 31, 25, 3), (1, 152, 32, 25, 33), (1, 152, 224, 4, 15), (1, 152, 246, 9, 1),
    (1, 153, 74, 17, 1), (1, 158, 112, 5, 41), (1, 160, 72, 17, 2), (1, 162, 88, 5, 7), (1, 164, 64, 2, 17),
    (1, 168, 70, 9, 2), (1, 168, 88, 9, 1), (1, 168, 88, 9, 7), (1, 176, 144, 33, 33), (1, 176, 174, 33, 2),
    (1, 205, 144, 3, 33), (1, 222, 156, 15, 2), (2, 1, 0, 15, 17), (2, 18, 16, 13, 17),
    (2, 56, 16, 57, 17), (2, 60, 0, 11, 17), (2, 106, 0, 7, 17), (2, 107, 0, 5, 17),
    (2, 130, 56, 15, 17),
    (2, 145, 56, 15, 17), (2, 192, 0, 15, 17), (2, 198, 56, 57, 17), (2, 230, 0, 25, 17), (11, 0, 0, 21, 25),
    (11, 0, 24, 105, 25), (11, 20, 0, 31, 25), (11, 50, 0, 105, 25), (11, 104, 24, 41, 25),
)
# Palettes that frames on pages 0 and 1 borrow: page, number.
BORROWED = (1, 9), (1, 10), (1, 12), (1, 15), (2, 8), (2, 9), (2, 12), (4, 11)
# Battle overlay (second picture pack of TRICMN 1). Its scripts only hold 8x8
# placeholders; the program fills in the rectangles, most of them from a table
# at 0x341670 of SLPS_258.87. Old picture and palette: rectangles.
OVERLAY = {
    ("c5d97859a8d8763b", "443b7bc9570880d1"):  # small digits, "?", "/", HP, EN
        [(x, 0, 16, 16) for x in range(0, 192, 16)] + [(192, 0, 40, 16), (232, 0, 40, 16)],
    ("c5d97859a8d8763b", "ad10f7c9f109db8"): [(x, 16, 48, 40) for x in range(0, 480, 48)],  # damage
    ("c5d97859a8d8763b", "2063db58e8e06acf"):  # the HP and EN bars grow by the pixel
        [(272, 0, 104, 8), (376, 0, 56, 8)] + [(272, 8, w, 8) for w in range(1, 105)] +
        [(376, 8, w, 8) for w in range(1, 57)],
    ("c5d97859a8d8763b", "fbcc017b59df2313"):  # titles
        [(0, y, 360, 40) for y in (56, 96, 136)] + [(x, y, 176, 40) for x in (0, 176) for y in (176, 216)]
        + [(360, y, 152, 40) for y in range(56, 217, 40)],
    ("a62912d172d2c786", "4a0b08d092520932"): [(0, 0, 15, 15)] + [(x, y, 32, 32) for x in (56, 88) for y in (144, 176, 208)],
    ("a62912d172d2c786", "a485b0cff95fdce"): [(x, y, 64, 48) for x in (24, 88) for y in (0, 48)],  # formations
    ("a62912d172d2c786", "a83dfdfbcc89dd26"): [(384, 0, 128, 128)],
    ("a62912d172d2c786", "d4e993a3ab0d7f40"): [(384, 128, 128, 128)],
    **{("a62912d172d2c786", c): [(120, 128, 168, 128), (256, 0, 128, 88), (152, 0, 104, 128), (288, 88, 96, 168)]
       for c in ("3e8e188872743820", "97394f2b482c7ba")},  # rings
}
# The same table of Special Disc is at 0x3B4320 of SLPS_259.20.
OVERLAY_SPECIAL = {
    ("8a0a7422929578", "443b7bc9570880d1"): OVERLAY["c5d97859a8d8763b", "443b7bc9570880d1"],
    ("8a0a7422929578", "5a39d8a8a8e7417f"): OVERLAY["c5d97859a8d8763b", "ad10f7c9f109db8"],
    ("8a0a7422929578", "2063db58e8e06acf"): OVERLAY["c5d97859a8d8763b", "2063db58e8e06acf"],
    ("8a0a7422929578", "fbcc017b59df2313"): OVERLAY["c5d97859a8d8763b", "fbcc017b59df2313"],
    ("433b9bc2262c24c6", "4a0b08d092520932"): [(0, 0, 63, 63)] + [(64, y, 32, 32) for y in range(64, 225, 32)],
    ("433b9bc2262c24c6", "a485b0cff95fdce"): [(0, y, 64, 48) for y in range(64, 209, 48)],
    ("433b9bc2262c24c6", "a83dfdfbcc89dd26"): [(384, 0, 128, 128), (384, 128, 128, 128)],
    **{("433b9bc2262c24c6", c): [(384, 128, 128, 128), *OVERLAY["a62912d172d2c786", "3e8e188872743820"]]
       for c in ("aa66c677d76abf3f", "e4bd2fcee53424cc")},  # rings, frame
}
KEY = np.dtype([
    ("t", "<u2"), ("n", "u1"), ("r", "u1"), ("p", "<u4"), ("head", "V28"), ("b", "<u4"),
    ("u", "<i2"), ("v", "<i2"), ("du", "<i2"), ("dv", "<i2"), ("c", "V4"), ("m", "u1", (8,))])


def xxh(a):
    return xxhash.xxh3_64_intdigest(np.ascontiguousarray(a).tobytes())


def _column(rows, repeat, step):
    top = [[v + s + k for k in repeat for v in r] for r in rows for s in (0, step)]
    half = len(top) * len(top[0])
    return np.array(top + [[v + half for v in r] for r in top])


# Order of the texels within one GS block (columnTable8 / columnTable4).
COLUMN8 = _column([[0, 4, 16, 20, 32, 36, 48, 52], [33, 37, 49, 53, 1, 5, 17, 21],
                   [96, 100, 112, 116, 64, 68, 80, 84], [65, 69, 81, 85, 97, 101, 113, 117]], (0, 2), 8)
COLUMN4 = _column([[0, 8, 32, 40, 64, 72, 96, 104], [65, 73, 97, 105, 1, 9, 33, 41],
                   [192, 200, 224, 232, 128, 136, 160, 168], [129, 137, 161, 169, 193, 201, 225, 233]],
                  (0, 2, 4, 6), 16)


def whole_hash(a, group):
    """TEX0 hash of a whole texture: its GS blocks, row by row."""
    order = COLUMN4 if group else COLUMN8
    bh, bw = order.shape
    h, w = a.shape
    blocks = a.reshape(h // bh, bh, w // bw, bw).swapaxes(1, 2).reshape(-1, bh * bw)
    out = np.empty_like(blocks)
    out[:, order.ravel()] = blocks
    if group:
        out = out[:, ::2] | out[:, 1::2] << 4
    return xxh(out)


def region_hash(a, x, y, w, h, group):
    """TEX0 hash of a region: its texels row by row. One as wide as the texture that
    starts at the top is hashed by whole GS blocks, like a whole texture."""
    step = (COLUMN4 if group else COLUMN8).shape[0]
    if w == a.shape[1] and y == 0 and h >= step:
        return whole_hash(a[:-(-h // step) * step], group)
    return xxh(a[y:y + h, x:x + w])


@lru_cache(None)
def layout(kind, w, h):
    if kind == 5:
        return np.array([_psmt8_stored_offset(x, y, w) for y in range(h) for x in range(w)]), None
    at = [_stored_location(x, y, w, h, row_major_pages=True) for y in range(h) for x in range(w)]
    return np.array([a for a, _ in at]), np.array([n * 4 for _, n in at], np.uint8)


class Pack:
    """One TIM2 pack as bind_texture lays it out."""

    def __init__(self, data, pictures, group):
        self.group, self.pictures = group, []
        for p in pictures[:8]:
            raw = np.frombuffer(data, np.uint8, p.image_size, p.offset + p.header_size)
            at, shift = layout(p.image_type, p.width, p.height)
            a = raw[at] if shift is None else raw[at] >> shift & 15
            self.pictures.append(a.reshape(p.height, p.width))
        q = pictures[0]
        start, end = q.offset + q.header_size + q.image_size, q.offset + q.total_size
        self.clut = np.frombuffer(data[start:start + (end - start) // 4 * 4], "<u4")
        self.whole = lru_cache(None)(lambda i: whole_hash(self.pictures[i], group))
        self.palette = lru_cache(None)(self._palette)

    def _palette(self, bank, csa):
        at = bank * 256 + (CSM1[(csa * 16 + np.arange(16)) & 255] if self.group else CSM1)
        return self.clut[at] if at.max() < len(self.clut) else None


def solid_edges(alpha):
    """Which texels of the left, top, right and bottom edge are opaque, with an
    opaque one behind them: bit n is row or column n. cut_pack.py mends these."""
    if min(alpha.shape) < 2:
        return ""
    full = alpha >= 128
    sides = [full[:, 0] & full[:, 1], full[0] & full[1], full[:, -1] & full[:, -2], full[-1] & full[-2]]
    masks = [int("".join("01"[v] for v in side[::-1]), 2) for side in sides]
    return ",".join(f"{m:x}" for m in masks) if any(masks) else ""


def packs(data):
    out, at = {}, data.find(b"TIM2")
    while at >= 0:
        try:
            ps = parse_tim2(data, offset=at).pictures
        except ValueError:
            at = data.find(b"TIM2", at + 4)
            continue
        kind = ps[0].image_type
        if kind in (4, 5):
            out.setdefault(int(kind == 4), Pack(data, ps, int(kind == 4)))
        q = ps[-1]
        at = data.find(b"TIM2", q.offset + q.header_size + q.image_size)
    return out


def track_rects(k):
    """(x, y, w, h, group, picture, bank, csa) of every draw of one track."""
    b, m = k["b"], k["m"]
    # Hidden keys count only when the 16:9 battles draw them (bit 23).
    ok = ((b >> 31 == 0) | (b >> 23 & 1 == 1)) & (b >> 14 & 1 == 0)
    if not ok.any():
        return
    group, picture, bank = m[:, 3] & 3, m[:, 3] >> 2 & 15, m[:, 2] & 7
    csa = np.where((group == 1) & (b >> 12 & 1 == 0), m[:, 2] >> 3, 0)
    tail = np.stack([group, picture, bank, csa], 1).astype(int)
    mode1 = b >> 8 & 3 == 1

    def rect(du, dv, u, v, i):
        x, y, w, h = du & 511, dv & 511, u, v
        if mode1[i]:
            e = m[i, 4:].astype(int)
            if b[i] >> 10 & 1:  # REGION_REPEAT: mask, then fix
                x, w = e[1], ((e[0] - 1 & 255) | e[1]) + 1 - e[1]
            else:
                x, w = x + e[0], w - e[0] - e[1] + 1
            if b[i] >> 11 & 1:
                y, h = e[3], ((e[2] - 1 & 255) | e[3]) + 1 - e[3]
            else:
                y, h = y + e[2], h - e[2] - e[3] + 1
        return (int(x), int(y), int(w), int(h), *map(int, tail[i]))

    f = [k[c].astype(int) for c in ("du", "dv", "u", "v")]
    rows = np.concatenate([np.stack(f, 1), tail, m[:, 4:], (b >> 8 & 15)[:, None]], 1)
    _, first = np.unique(rows[ok], axis=0, return_index=True)
    for i in np.nonzero(ok)[0][first]:
        yield rect(*(c[i] for c in f), i)
    if len(k) > 1:
        t = k["t"].astype(int)
        gap = t[1:] - t[:-1]
        moves = np.any([c[1:] != c[:-1] for c in f], 0) | (
            mode1[:-1] & (b[:-1] >> 7 & 1 == 1) & np.any(m[1:, 4:] != m[:-1, 4:], 1))
        for i in np.nonzero(ok[:-1] & (gap > 1) & moves & (b[:-1] >> 5 & 1 == 1))[0]:
            part = np.arange(1, gap[i], dtype=np.float32) / np.float32(gap[i])
            for q in zip(*(np.trunc(np.float32(c[i]) + part * np.float32(c[i + 1] - c[i])).astype(int) for c in f)):
                yield rect(*q, i)


def script_rects(data, blocks):
    out = set()
    for _, lo, hi in blocks:
        table = A.resource(data, lo, hi).table
        for s, e in zip(table, table[1:]):
            for j, p, last in A.tracks(data, s, e):
                if j >= 0 and not (j and data[p + 1] >= 128):
                    out.update(track_rects(np.frombuffer(A.decode(data, j, p, last)[1], KEY)))
    return out


def map_rects(data, index):
    if index in tbg.EMPTY:
        return set()
    return {(u, v, m.w, m.h, group, picture, bank, 0)
            for m in tbg.background(data, index).layers
            for u, v, group, picture, bank, _ in m.tiles.values()}


def archive(name):
    if name != "TRICMN":
        return A.Archive(name)
    # Our discs keep one copy per language behind the first; the table names the first.
    a = A.Archive.__new__(A.Archive)
    directory, blob = (A.members()[f"BTL/{name}.{k}"] for k in ("SEG", "BIN"))
    with A.DISC.open("rb") as f:
        f.seek(directory.extent_lba * 2048)
        a.offsets = A.words(f.read(directory.size), 0, A.ARCHIVES[name] + 1)
    a.name, a.base = name, blob.extent_lba * 2048
    return a


@lru_cache(None)
def edition(disc):
    names = [str(m) for m in member_map(scan_iso9660(Path(disc)))]
    programs = ("sp", "SLPS_259"), ("best", "SLPS_732")
    return next((e for e, n in programs if any(m.startswith(n) for m in names)), "original")


COUNTS = dict(A.ARCHIVES)
COUNTS_SPECIAL = {**COUNTS, "TWP": 1263, "TRB": 338, "TICI": 229, "TBG": 155}


def use(disc):
    """Point the readers of the decomp at a disc."""
    special = edition(disc) == "sp"
    A.DISC = Path(disc)
    A.members.cache_clear()
    A.ARCHIVES.update(COUNTS_SPECIAL if special else COUNTS)
    tbg.OVERLAP = {37, 38} if special else {36, 37, 38}  # Special Disc mended 36


@lru_cache(4)
def member(disc, name, index):
    use(disc)
    if name == "TBG":
        return archive(name).read(index), []
    return archive(name).file(index)


def old_name(tex, clut, bits):
    """What versions before 2.0 called a whole texture."""
    return f"{tex:x}-{clut:x}-{bits | 0x4000:08x}.png"


def library_rows(own, draws):
    """The library draws a unit without a region and with colour 0 of its palette cleared."""
    for group, picture, bank, csa in draws:
        pk = own.get(group)
        c = pk.palette(bank, csa) if pk and picture < len(pk.pictures) else None
        if c is None:
            continue
        clear = c.copy()
        clear[0] = 0
        h, w = pk.pictures[picture].shape
        tex, clut = pk.whole(picture), xxh(clear)
        bits = (0x14 if group else 0x13) | (w.bit_length() - 1) << 6 | (h.bit_length() - 1) << 10
        for palette in {clut, xxh(c)}:
            yield "BA", f"{tex:x}-{clut:x}-{bits:08x}.png", old_name(tex, palette, bits), 0, 0, w, h, w, ""


def job(args):
    disc, stock, name, index = args
    data, blocks = member(disc, name, index)
    use(disc)
    stats, rows = Counter(), set()
    rects = map_rects(data, index) if name == "TBG" else script_rects(data, blocks)
    if not rects:
        return rows, stats
    own = packs(data)
    if name == "TRB":
        rows.update(library_rows(own, {q[4:] for q in rects}))
    base = packs(member(stock, name, index)[0]) if disc != stock else own
    found, stats = rect_rows(own, base, rects, FOLDER.get(name, "BA"))
    return rows | found, stats


def rect_rows(own, base, rects, folder):
    """Names for the rectangles drawn from one member's packs; base is the same member of the stock disc."""
    stats, rows = Counter(), set()
    colours = {}  # palettes of this member by hash
    for q in {q[4:8] for q in rects}:
        pk = own.get(q[0])
        c = pk.palette(q[2], q[3]) if pk else None
        if c is not None:
            colours[xxh(c)] = c
    for x, y, w, h, group, picture, bank, csa in rects:
        pk = own.get(group)
        if pk is None or picture >= len(pk.pictures):
            stats["no such picture"] += 1
            continue
        a, c = pk.pictures[picture], pk.palette(bank, csa)
        H, W = a.shape
        if c is None:
            stats["no such palette"] += 1
            continue
        if w <= 0 or h <= 0:
            stats["empty"] += 1
            continue
        if x < 0 or y < 0 or x + w > W or y + h > H:
            stats["beyond the texture"] += 1
            continue
        part = a[y:y + h, x:x + w]
        used = c[np.unique(part)]
        if not (used >> 24).any():
            stats["fully clear"] += 1
            continue
        clut, kind = xxh(c), 0x14 if group else 0x13
        whole = pk.whole(picture)
        if base is not own:
            # A picture our discs changed elsewhere (drawn 16:9 sides).
            other = base.get(group)
            if other and picture < len(other.pictures) and other.pictures[picture].shape == a.shape \
                    and np.array_equal(other.pictures[picture][y:y + h, x:x + w], part):
                whole = other.whole(picture)
        bits = kind | (W.bit_length() - 1) << 6 | (H.bit_length() - 1) << 10
        rw, rh = 0 if w == W else w, 0 if h == H else h
        region = f"-r{rw}x{rh}" if rw or rh else ""
        tex = region_hash(a, x, y, w, h, group) if region else pk.whole(picture)
        new = f"{tex:x}-{clut:x}{region}-{bits:08x}.png"
        place = x, y, w, h, W, solid_edges(c[part] >> 24)
        rows.add((folder, new, old_name(whole, clut, bits), *place))
        # Another palette will do when it gives this part the same colours.
        for other, d in colours.items():
            if other != clut and len(d) == len(c) and np.array_equal(d[np.unique(part)], used):
                rows.add((folder, new, old_name(whole, other, bits), *place))
                stats["same colours under another palette"] += 1
        stats["named"] += 1
    return rows, stats


def offset_table(words, size):
    """The longest rising run of words from 0 to the size of a file."""
    best = []
    for end in np.nonzero(words == size)[0]:
        start = end
        while start and words[start - 1] < words[start]:
            start -= 1
        if words[start] == 0 and end - start > len(best):
            best = words[start:end + 1].tolist()
    return best


def portraits(disc, edition):
    """Stored story portraits (VT1 group 11), id 2 first."""
    exe, outer, groups = PROFILES[edition]
    files = member_map(scan_iso9660(Path(disc)))
    with open(disc, "rb") as f:
        def read(name):
            f.seek(files[name].extent_lba * 2048)
            return f.read(files[name].size)
        exe, archive = read(exe), read("DATA/VT1.BIN")
    g = groups["story"]
    base = read_words(exe, outer, g.index + 2)[g.index]
    at = read_words(exe, g.table, g.count + 1)
    return [archive[base + a:base + b] for a, b in zip(at[2:], at[3:])]


def portrait(raw):
    data = decode_production(raw).output
    at, _ = layout(5, 512, 512)
    c = np.frombuffer(data, "<u2", 256)[CSM1].astype("<u4")
    rgba = (c & 31) << 3 | (c >> 5 & 31) << 11 | (c >> 10 & 31) << 19 | np.where(c > 0, 0x80000000, 0).astype("<u4")
    return np.frombuffer(data, np.uint8, 512 * 512, 512)[at].reshape(512, 512), xxh(rgba)


def beside(a):
    """Row and column 512 that the 513x513 rectangle of the intermission reads
    behind its picture: parts of the picture stored 324 GS blocks later."""
    def texel(x, y):
        block = (y // 64 * 4 + x // 128) * 32 + BLOCK8[y % 64 // 16][x % 128 // 16] - 324
        page, block = divmod(block, 32)
        by, bx = np.argwhere(BLOCK8 == block)[0]
        x, y = page % 4 * 128 + bx * 16 + x % 16, page // 4 * 64 + by * 16 + y % 16
        return a[y, x] if y < 512 else 0
    return np.array([texel(x, 512) for x in range(513)]), np.array([texel(512, y) for y in range(448, 512)])


def beside_special(disc):
    """The same on Special Disc, where the picture behind is always chunk 30 of VT1."""
    exe = PROFILES["sp"][0]
    files = member_map(scan_iso9660(Path(disc)))
    with open(disc, "rb") as f:
        f.seek(files[exe].extent_lba * 2048)
        words = np.frombuffer(f.read(files[exe].size // 4 * 4), "<u4")
        a, b = offset_table(words, files["DATA/VT1.BIN"].size)[30:32]
        f.seek(files["DATA/VT1.BIN"].extent_lba * 2048 + a)
        data = bytes(decode_production(f.read(b - a)).output)
    picture = Pack(data, parse_tim2(data, offset=data.find(b"TIM2")).pictures[:1], 0).pictures[0]
    row = np.zeros(513, np.uint8)
    row[256:512] = picture[384, :256]
    return row, np.zeros(64, np.uint8)


def portrait_rows(args):
    raw, neighbours = args
    a, clut = portrait(raw)
    tex = whole_hash(a, 0)
    source = old_name(tex, clut, 0x2653)
    # Dialogue, saves: the whole picture. Intermission: one texel too many each way.
    rows = [("face", f"{tex:x}-{clut:x}-00002653.png", source, 0, 0, 512, 512, 512, "")]
    b = np.empty((513, 513), np.uint8)
    b[:512, :512], b[:448, 512] = a, a[64:, 0]
    for row, column in neighbours:
        b[512], b[448:512, 512] = row, column
        rows.append(("face", f"{xxh(b):x}-{clut:x}-r513x513-00002653.png", source, 0, 0, 513, 513, 512, ""))
    return rows


def menu_members(disc, edition):
    """Decoded chunks of KVMDATA (pictures) and KVPDATA (draw records)."""
    files = member_map(scan_iso9660(Path(disc)))
    with open(disc, "rb") as f:
        def read(name):
            f.seek(files[name].extent_lba * 2048)
            return f.read(files[name].size)
        exe = read(PROFILES[edition][0])
        words = np.frombuffer(exe[:len(exe) // 4 * 4], "<u4")
        for name in ("KURODATA/KVMDATA.BIN", "KURODATA/KVPDATA.BIN"):
            data = read(name)
            best = offset_table(words, len(data))
            if not best:
                raise ValueError(f"no offset table for {name}")
            out = []
            for a, b in zip(best, best[1:]):
                try:
                    out.append(decode_production(data[a:b]).output)
                except ValueError:
                    out.append(data[a:b])  # stored as it is
            yield out


def menu_rects(records, drawn=DRAWN):
    """A draw record ends with u0 v0 u1 v1, all inclusive; its page number is the chunk number."""
    rects = set(drawn)
    for d in records:
        for at in range(0, len(d) - 21, 2):
            n = {5: 22, 7: 34}.get(d[at] & 15)
            if n and at + n <= len(d) and not d[at + 2] and d[at + 3] < 2:
                u0, v0, u1, v1 = d[at + n - 4:at + n]
                rects.add((d[at + 4] & 15, min(u0, u1), min(v0, v1), abs(u1 - u0) + 1, abs(v1 - v0) + 1))
    return rects


def menu_page(data):
    """The 256x256 page of 4-bit letters in one chunk, stored row by row."""
    at = data.find(b"TIM2")
    if at < 0:
        return None
    p = parse_tim2(data, offset=at).pictures[0]
    if (p.width, p.height, p.image_type) != (256, 256, 4):
        return None
    raw = np.frombuffer(data, np.uint8, p.image_size, p.offset + p.header_size)
    return np.stack([raw & 15, raw >> 4], 1).reshape(256, 256)


def menu_cells(a, clut, rects):
    for x, y, w, h in rects:
        rw, rh = 0 if w == 256 else w, 0 if h == 256 else h
        if rw or rh:
            yield f"{region_hash(a, x, y, w, h, 1):x}-{clut:x}-r{rw}x{rh}-00002214.png", (x, y, w, h)


def palettes(chunk):
    """The palettes of sixteen 16-bit colours behind a menu page, as the GS reads them."""
    p = parse_tim2(chunk, offset=chunk.find(b"TIM2")).pictures[0]
    at = p.offset + p.header_size + p.image_size
    c = np.frombuffer(chunk[at:p.offset + p.total_size], "<u2").astype("<u4").reshape(-1, 16)
    return (c & 31) << 3 | (c >> 5 & 31) << 11 | (c >> 10 & 31) << 19 | np.where(c > 0, 0x80000000, 0).astype("<u4")


def menu_rows(discs, drawn=DRAWN):
    """Letters, digits, buttons and frames on the 256x256 pages."""
    members = [tuple(menu_members(disc, edition)) for disc, edition in discs]
    rects = set().union(*(menu_rects(records, drawn) for _, records in members))
    for number in (*range(10), 11):
        done = set()
        for pages, _ in members:  # the stock discs first: a part we left alone belongs to their page
            a = menu_page(pages[number]) if number < len(pages) else None
            if a is None:
                continue
            tex = whole_hash(a, 1)
            # The palettes of page 2 are used on other pages too.
            borrowed = [palettes(pages[p])[i] for p, i in BORROWED] if number < 2 and drawn is DRAWN_SPECIAL else []
            for colours in [*palettes(pages[number]), *palettes(pages[2])[:2], *borrowed]:
                clut = xxh(colours)
                source = old_name(tex, clut, 0x2214)
                cells = [(f"{tex:x}-{clut:x}-00002214.png", (0, 0, 256, 256))]
                cells += menu_cells(a, clut, sorted(q[1:] for q in rects if q[0] == number))
                for name, rect in cells:
                    if name not in done:
                        done.add(name)
                        yield "ui", name, source, *rect, 256, ""


def effects(disc, edition):
    """The packed chunks of VEFF2DX; their offset table is in the program or HB.BIN."""
    files = member_map(scan_iso9660(Path(disc)))
    with open(disc, "rb") as f:
        def read(name):
            f.seek(files[name].extent_lba * 2048)
            return f.read(files[name].size)
        data = read("EFF/VEFF2DX.BIN")
        best = max((offset_table(np.frombuffer(raw[:len(raw) // 4 * 4], "<u4"), len(data))
                    for raw in map(read, (PROFILES[edition][0], "HEDBDY/HB.BIN"))), key=len)
    return [data[a:b] for a, b in zip(best, best[1:])]


def effect(disc, edition, number):
    data = bytes(decode_production(effects(disc, edition)[number]).output)
    return Pack(data, parse_tim2(data, offset=data.find(b"TIM2")).pictures[:1], 1)


def effect_rects(data):
    """What a story effect draws: x, y, w, h, group, picture, bank, csa.

    The chunk starts with a count, the offset of the animation and pairs of offset
    and size. The animation holds, for each frame, the number of its first quad, then
    the quads: shape, four corners, colour, rectangle, texture. The lists of
    colours, rectangles, blend states and textures follow; their offsets are in its head."""
    if len(data) < 64:
        return set()
    at = int.from_bytes(data[4:8], "little")
    head = np.frombuffer(data, "<u4", 5, at + 16)
    frames, lists = int(head[0]) & 0xffff, [at + 16 + int(v) for v in head[1:]]
    start = at + 38 + 2 * (frames + 1)
    if not start < lists[0] < lists[1] < lists[2] < lists[3] < len(data):
        return set()
    quads = np.frombuffer(data, "<u2", (lists[0] - start) // 24 * 12, start).reshape(-1, 12)
    areas = np.frombuffer(data, "<i2", (lists[2] - lists[1]) // 8 * 4, lists[1]).reshape(-1, 4).tolist()
    rects = set()
    for area, texture in {(int(a), int(t)) for a, t in quads[:, 10:]}:
        word = int.from_bytes(data[lists[3] + 4 * texture:lists[3] + 4 * texture + 4], "little") >> 16
        group = word >> 8 & 1
        bank, csa = (word >> 7 & 1, word >> 3 & 15) if group else (word & 31, 0)
        if area < len(areas):
            rects.add((*areas[area], group, word >> 10 & 7, bank, csa))
    return rects


def effect_job(args):
    chunk, stock, common = args
    data = bytes(decode_production(chunk).output)
    own = packs(data)
    if not own:  # the effects that stay loaded share the picture of chunk 0
        chunk = stock = common
        own = packs(bytes(decode_production(common).output))
    base = packs(bytes(decode_production(stock).output)) if stock != chunk else own
    return rect_rows(own, base, effect_rects(data), "BA")


def scenario_rows(disc, edition):
    pack = effect(disc, edition, SCENARIO)
    for csa in range(16):
        colours = pack.palette(0, csa)
        if colours is not None:
            tex, clut = pack.whole(0), xxh(colours)
            yield "ui", f"{tex:x}-{clut:x}-00002214.png", old_name(tex, clut, 0x2214), 0, 0, 256, 256, 256, ""


def overlay_pack(disc):
    data = bytes(member(disc, "TRICMN", 1)[0])
    at = data.find(b"TIM2", data.find(b"TIM2") + 4)
    return Pack(data, parse_tim2(data, offset=at).pictures, 1)


def overlay_rows(stock, disc, overlay):
    pack, own = overlay_pack(stock), overlay_pack(disc)
    number = {f"{pack.whole(i):x}": i for i in range(len(pack.pictures))}
    for (tex, clut), rects in overlay.items():
        i = number[tex]
        name = old_name(own.whole(i), int(clut, 16), 0x2254)
        yield "ui", name.replace("-00006", "-00002"), name, 0, 0, 512, 256, 512, ""
        for x, y, w, h in rects:
            part, here = (p.pictures[i][y:y + h, x:x + w] for p in (pack, own))
            whole = (pack if np.array_equal(part, here) else own).whole(i)
            source = old_name(whole, int(clut, 16), 0x2254)
            yield "ui", f"{xxh(here):x}-{clut}-r{w}x{h}-00002254.png", source, x, y, w, h, 512, ""


def renamed_rows():
    """Pictures drawn whole keep their name but for one bit that newer versions leave out."""
    for name in (*WHOLE_UI, *WHOLE_SPECIAL):
        tex, clut, bits = name.split("-")
        bits, source = int(bits, 16) & ~0x4000, f"{name}.png"
        w, h = 1 << (bits >> 6 & 15), 1 << (bits >> 10 & 15)
        yield "ui", f"{tex}-{clut}-{bits:08x}.png", source, 0, 0, w, h, w, ""
        for seen in NEW_GAME.get(clut, ()):
            yield "ui", f"{seen}-{clut}-r513x513-{bits:08x}.png", source, 0, 0, 513, 513, w, ""
        if f"{tex}-{clut}" == TITLE[0]:
            yield "ui", TITLE[1], source, 0, 0, 640, 448, w, ""
    for name, parts in PARTS_SPECIAL.items():
        _, clut, bits = name.split("-")
        bits = int(bits, 16) & ~0x4000
        for part in parts:
            tex, region = part.split("-")
            w, h = map(int, region[1:].split("x"))
            yield "ui", f"{tex}-{clut}-{region}-{bits:08x}.png", f"{name}.png", 0, 0, w, h, 1 << (bits >> 6 & 15), ""


def digest(args):
    disc, name, index = args
    return hashlib.sha256(member(disc, name, index)[0]).digest()


def own_palette_first(row):
    return row[:2], row[1].split("-")[1] != row[2].split("-")[1], row[2:]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("table", type=Path)
    ap.add_argument("--disc", type=Path, action="append", default=[], help="further discs (translated ones)")
    ap.add_argument("--workers", type=int, default=8)
    o = ap.parse_args()
    stock = {"original": str(SOURCES / "original.iso"), "best": str(SOURCES / "best.iso"),
             "sp": str(next(SOURCES.glob("*Special Disc*.iso")))}
    discs = [*stock.values(), *map(str, o.disc)]
    main_discs = [d for d in discs if edition(d) != "sp"]
    seen, jobs, rows, stats = set(), [], set(), defaultdict(Counter)
    origin = defaultdict(list)  # whole texture -> where the discs keep it, the Japanese ones first

    def place(found, name, number, disc):
        kind = "SP " * (edition(disc) == "sp") + "ZH " * (disc not in stock.values())
        for source in {r[2] for r in found}:
            origin[source].append(f"{kind}{name} {number}".strip())

    with Pool(o.workers) as pool:
        listed = [(d, n, i) for d in discs for n, c in (COUNTS_SPECIAL if edition(d) == "sp" else COUNTS).items()
                  for i in range(c)]
        for (d, n, i), h in zip(listed, pool.imap(digest, listed, 16)):
            if (n, h) not in seen:
                seen.add((n, h))
                jobs.append((d, stock["sp" if edition(d) == "sp" else "original"], n, i))
        print(Counter(discs.index(j[0]) for j in jobs), "members by disc", flush=True)
        for (d, _, n, i), (r, s) in zip(jobs, pool.imap(job, jobs, 4)):
            stats[n] += s
            rows |= r
            place(r, f"BTL/{n}.BIN", i, d)
        faces = [portraits(stock[e], e) for e in ("original", "best", "sp")]
        chunks = {d: effects(d, edition(d)) for d in discs}
        first = {}
        for d in discs:
            base = chunks[stock["sp" if edition(d) == "sp" else "original"]]
            for i, c in enumerate(chunks[d]):
                if c:
                    first.setdefault((c, chunks[d][0]), (c, base[i] if i < len(base) else c, chunks[d][0]))
        numbers = {}
        for d in discs:
            for i, c in enumerate(chunks[d]):
                numbers.setdefault((c, chunks[d][0]), (i, d))
        for key, (r, s) in zip(first, pool.imap(effect_job, first.values(), 4)):
            stats["VEFF2DX"] += s
            rows |= r
            place(r, "EFF/VEFF2DX.BIN", *numbers[key])
        main_faces, sp_faces = {*faces[0], *faces[1]}, set(faces[2])
        neighbours = [beside(portrait(faces[0][i - 2])[0]) for i in HEROES]
        special = [beside_special(d) for d in discs if edition(d) == "sp"]
        ids = {}
        for e, stored in zip(("original", "best", "sp"), faces):
            for i, p in enumerate(stored, 2):
                ids.setdefault(p, (i, stock[e]))
        faces = [(p, neighbours * (p in main_faces) + special * (p in sp_faces)) for p in sorted(main_faces | sp_faces)]
        for (p, _), found in zip(faces, pool.imap(portrait_rows, faces, 16)):
            rows.update(found)
            place(found, "DATA/VT1.BIN", *ids[p])
    ui = []

    def screens(found, name, number, disc):
        found = list(found)
        ui.extend(found)
        place(found, name, number, disc)

    screens(menu_rows([(d, edition(d)) for d in main_discs]), "KURODATA/KVMDATA.BIN", "", discs[0])
    screens(renamed_rows(), "", "", discs[0])
    special = [(d, "sp") for d in discs if edition(d) == "sp"]
    screens(menu_rows(special, DRAWN_SPECIAL), "KURODATA/KVMDATA.BIN", "", stock["sp"])
    for d in main_discs:
        screens(scenario_rows(d, edition(d)), "EFF/VEFF2DX.BIN", SCENARIO, d)
        screens(overlay_rows(stock["original"], d, OVERLAY), "BTL/TRICMN.BIN", 1, d)
    for d in discs:
        if edition(d) == "sp":
            screens(overlay_rows(stock["sp"], d, OVERLAY_SPECIAL), "BTL/TRICMN.BIN", 1, d)
    battle = {r[1] for r in rows}
    rows.update(r for r in ui if r[1] not in battle)
    # One place is enough for each pair of a name and a whole texture. The texture
    # under the name's own palette comes before those that only share its colours.
    first = {}
    for r in sorted(rows):
        first.setdefault(r[1:3], r)
    o.table.parent.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(o.table, "wb", mtime=0) as f:
        f.write(b"folder\tname\tsource\tx\ty\tw\th\twidth\tsolid\n")
        for r in sorted(first.values(), key=own_palette_first):
            f.write(("\t".join(map(str, r)) + "\n").encode())
    names = defaultdict(set)
    for r in first.values():
        names[r[2]].add(r[:2])
    with gzip.GzipFile(o.table.with_name("whole-textures.tsv.gz"), "wb", mtime=0) as f:
        f.write(b"source\tfolder\tfiles\torigin\n")
        for source, found in sorted(names.items()):
            places = list(dict.fromkeys(p for p in origin[source] if p))
            more = f" (+{len(places) - 1})" if len(places) > 1 else ""
            at = places[0] if places else PLACES.get(source.split("-")[0], "")
            f.write("\t".join((source, "/".join(sorted({n for n, _ in found})), str(len(found)), at + more)).encode() + b"\n")
    for n, s in stats.items():
        print(n, dict(s))
    print(len(first), "rows,", len({r[1] for r in first.values()}), "names,", len({r[2] for r in first.values()}), "whole textures")


if __name__ == "__main__":
    main()
