#!/usr/bin/env python3
"""Author the Simplified episode intro-card words in the VT1 intro atlas (2026-12-05).

The episode intro card spells 第N話 from a 416x24 strip (digits, 第, 話) and shows 最終話 from picture 0 of the
same atlas (srwz/intro_atlas.py). The stock glyphs are a heavy Mincho drawn about twice as wide as tall (the card
squeezes them back), so horizontal strokes are half-intensity one-pixel lines. Indexes are grey levels
(0 = clear, 15 = full ink).

Only the radical that differs in Simplified is redrawn: 話 -> 话 (言 -> 讠) and 終 -> 终 (糸 -> 纟). The right
halves (舌, 冬) and 最 keep their stock pixels. The new radical comes from Songti SC Black's 话 / 终, scaled so
the whole character's ink box matches the stock character's, with grey level = coverage. The strip's 話 and
picture 0's 話 are the same pixels, so both get the same 话.

The final-episode tagline (picture 1) waits for its translation.

Simplified cells go into config/assets/vt1-intro-atlas-zh.json; the Traditional overlay copy has no cells (話 and
最終話 are already Traditional). Rerun after changing a setting:

  python3 tools/author_vt1_intro_cells.py [--preview PNG]
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from srwz.codec import decode_production  # noqa: E402
from srwz.intro_atlas import CONFIG, SIZE, logical  # noqa: E402
from srwz.iso9660 import member_map, scan_iso9660  # noqa: E402

SC_CONFIG = ROOT / CONFIG
TC_CONFIG = ROOT / 'config/zh-hant/overlay' / CONFIG
FONT, FACE = Path('/System/Library/Fonts/Supplemental/Songti.ttc'), 0          # Songti SC Black
EM = 240                                                                       # render size (px) before scaling
FILE = lambda va: va - 0x100000 + 0x1A80                                       # main-game SLPS VA -> file offset
EDITIONS = {
    # key: (source ISO, executable, VT1 table, inner title table, group, table entries, atlas piece, first title)
    'original': ('original.iso', 'SLPS_258.87', FILE(0x3F8680), FILE(0x41A2B0), 8, 117, 5, 9),
    'best': ('best.iso', 'SLPS_732.70', FILE(0x3F8E00), FILE(0x41AA30), 8, 117, 5, 9),
    'sp': ('Super Robot Taisen Z - Special Disc [J].iso', 'SLPS_259.20', 0x353790, 0x3763E0, 9, 28, 4, 6),
}
# Picture 0 (最終話): rows 34-59; 終 owns columns 56-101, 話 102-153. The strip's 話 is picture 0's 話 moved by
# (+264, -36): strip column 366 = picture column 102, strip row 0 = picture row 36.
TOP, ROWS = 34, 26
WORDS = [
    # id, character, Simplified, stock columns (x0, x1); new_left = columns of the new render kept (the radical);
    # stock_mask = stock pixels kept: columns from stock_from on, plus extra (y0, y1, x0, x1) boxes (stroke ends of
    # 冬 that reach left of the split), relative to x0 and TOP.
    dict(id='final-episode-zhong', ja='終', sc='终', cols=(56, 102), new_left=(0, 22), new_cut=[(8, 12, 20, 22)],
         stock_from=24, stock_extra=[(8, 12, 22, 24)]),
    dict(id='episode-hua', ja='話', sc='话', cols=(102, 154), new_left=(0, 20), new_cut=[],
         stock_from=23, stock_extra=[]),
]
STRIP_SHIFT = (264, -36)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def z(data: bytes) -> str:
    return base64.b64encode(zlib.compress(data, 9)).decode('ascii')


def read_member(iso: Path, name: str) -> bytes:
    m = member_map(scan_iso9660(iso))[name]
    with iso.open('rb') as f:
        f.seek(m.extent_lba * 2048)
        return f.read(m.size)


def stock_piece(key: str) -> tuple[bytes, dict]:
    iso_name, exe_name, vt1_table, title_table, group, count, index, first_title = EDITIONS[key]
    iso = ROOT / 'build/iso/sources' / iso_name
    exe, vt1 = read_member(iso, exe_name), read_member(iso, 'DATA/VT1.BIN')
    a, b = struct.unpack_from('<2I', exe, vt1_table + 4 * group)
    offsets = struct.unpack_from('<%dI' % count, exe, title_table)
    start, end = offsets[index], offsets[index + 1]
    data = decode_production(vt1[a + start:a + end]).output
    if len(data) != SIZE:
        raise SystemExit(f'{key}: intro atlas size drift')
    # The stage-title writers leave the pieces before the first title as on the stock disc, so after this step
    # those bytes, less the atlas slot, still hash as here (special_disc/writeback/stage_titles.py checks it).
    title_start = offsets[first_title]
    untouched = vt1[a:a + start] + vt1[a + end:a + title_start]
    return data, dict(group=group, index=index, start=start, end=end, title_start=title_start, group_size=b - a,
                      stock_sha256=sha(data), untouched_sha256=sha(untouched))


def hires(ch: str) -> np.ndarray:
    f = ImageFont.truetype(str(FONT), EM, index=FACE)
    im = Image.new('L', (EM * 2, EM * 2))
    ImageDraw.Draw(im).text((EM // 2, EM // 2), ch, 255, font=f)
    m = np.asarray(im, float) / 255
    ys, xs = np.nonzero(m > 0.02)
    return m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def box_average(m: np.ndarray, hx: float, hy: float, ox: float, oy: float, w: int, h: int) -> np.ndarray:
    """Coverage of the hi-res mask ``m`` placed at (ox, oy) on a w x h grid of hx x hy hi-res pixels per cell."""
    cw, ch = int(round(w * hx)), int(round(h * hy))
    c = np.zeros((ch, cw))
    y0, x0 = int(round(oy)), int(round(ox))
    ys, xs = slice(max(0, y0), min(ch, y0 + m.shape[0])), slice(max(0, x0), min(cw, x0 + m.shape[1]))
    c[ys, xs] = m[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
    integral = np.cumsum(np.cumsum(np.pad(c, ((1, 0), (1, 0))), 0), 1)
    ey = np.clip(np.round(np.arange(h + 1) * hy).astype(int), 0, ch)
    ex = np.clip(np.round(np.arange(w + 1) * hx).astype(int), 0, cw)
    s = integral[np.ix_(ey, ex)]
    area = (ey[1:] - ey[:-1])[:, None] * (ex[1:] - ex[:-1])[None, :]
    return (s[1:, 1:] - s[:-1, 1:] - s[1:, :-1] + s[:-1, :-1]) / area


def compose(word: dict, plane: np.ndarray) -> np.ndarray:
    x0, x1 = word['cols']
    stock = plane[TOP:TOP + ROWS, x0:x1]
    ys, xs = np.nonzero(stock)
    m = hires(word['sc'])
    hy, hx = m.shape[0] / (ys.max() - ys.min() + 1), m.shape[1] / (xs.max() - xs.min() + 1)
    new = np.clip(np.round(15 * box_average(m, hx, hy, xs.min() * hx, ys.min() * hy, x1 - x0, ROWS)), 0, 15)
    left = np.zeros_like(new)
    a, b = word['new_left']
    left[:, a:b] = new[:, a:b]
    for r0, r1, c0, c1 in word['new_cut']:
        left[r0:r1, c0:c1] = 0
    keep = np.zeros(stock.shape, bool)
    keep[:, word['stock_from']:] = True
    for r0, r1, c0, c1 in word['stock_extra']:
        keep[r0:r1, c0:c1] = True
    out = np.maximum(np.where(keep, stock, 0), left).astype(int)
    result = plane.copy()
    result[TOP:TOP + ROWS, x0:x1] = out
    return result


def cell(cid: str, surface: str, stock: np.ndarray, new: np.ndarray, text: dict, glyph: dict) -> dict:
    changed = np.argwhere(new != stock)
    (y0, x0), (y1, x1) = changed.min(0), changed.max(0) + 1
    before = stock[y0:y1, x0:x1].astype(np.uint8).tobytes()
    after = new[y0:y1, x0:x1].astype(np.uint8).tobytes()
    return dict(id=cid, surface=surface, rect=[int(x0), int(y0), int(x1 - x0), int(y1 - y0)], text=text,
                before_sha256=sha(before), after_sha256=sha(after),
                before_zlib_base64=z(before), after_zlib_base64=z(after), glyph=glyph)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--preview', type=Path, help='write a stock/new PNG here')
    args = p.parse_args()
    pieces, stocks = {}, {}
    for key in EDITIONS:
        stocks[key], pieces[key] = stock_piece(key)
    data = stocks['original']
    for key in ('best', 'sp'):           # the cells' surfaces must be identical on every disc
        for surface in ('picture-0', 'strip'):
            if logical(stocks[key], surface) != logical(data, surface):
                raise SystemExit(f'{key}: {surface} differs from Original')
    pic = np.frombuffer(bytes(logical(data, 'picture-0')), np.uint8).reshape(256, 512).astype(int)
    strip = np.frombuffer(bytes(logical(data, 'strip')), np.uint8).reshape(24, 416).astype(int)
    dx, dy = STRIP_SHIFT
    if (strip[:, 366:416] != pic[36:60, 102:152]).any():
        raise SystemExit('strip 話 no longer matches picture 0 話')
    font = dict(font=f'{FONT.name}#{FACE} (Songti SC Black)', font_sha256=sha(FONT.read_bytes()))
    new = pic
    for word in WORDS:
        new = compose(word, new)
    new_strip = strip.copy()
    new_strip[:, 366:416] = new[36:60, 102:152]
    cells = [cell('final-episode', 'picture-0', pic, new, {'ja': '最終話', 'sc': '最终话'},
                  dict(font, words=[{k: w[k] for k in w if k not in ('id',)} for w in WORDS], top=TOP, rows=ROWS)),
             cell('episode-suffix', 'strip', strip, new_strip, {'ja': '話', 'sc': '话'},
                  dict(font, copied_from='final-episode 话 (picture-0 columns 102-151, rows 36-59)'))]
    doc = dict(schema_version=1,
               note='Episode intro-card atlas (第N話 strip, 最終話). Written by tools/author_vt1_intro_cells.py.',
               size=SIZE, pieces=pieces, cells=cells)
    SC_CONFIG.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n')
    TC_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    TC_CONFIG.write_text(json.dumps({**doc, 'note': doc['note'] + ' Traditional: the stock words are right.',
                                     'cells': []}, ensure_ascii=False, indent=2) + '\n')
    if args.preview:
        rows = [np.pad(pic[TOP:TOP + ROWS, :160], ((0, 0), (0, 256))), np.pad(new[TOP:TOP + ROWS, :160], ((0, 0), (0, 256))),
                strip[:, :416], new_strip[:, :416]]
        im = np.concatenate([np.concatenate([r, np.full((2, 416), 5)]) for r in rows]) * 17
        Image.fromarray(im.astype(np.uint8)).resize((im.shape[1] * 3, im.shape[0] * 3), Image.NEAREST).save(args.preview)
    print(json.dumps([(c['id'], c['rect']) for c in cells], ensure_ascii=False))


if __name__ == '__main__':
    main()
