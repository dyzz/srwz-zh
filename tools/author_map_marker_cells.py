#!/usr/bin/env python3
"""Author the Simplified map-marker words in the VT1 marker atlas (2026-12-04).

The tactical map draws its 援護 / 艦防 / 搭載 markers from one 256x256 4-bit atlas: VT1 chunk 7 on Original
and BEST, chunk 8 on the Special Disc (the decoded bytes are identical on all three discs). Its 64-byte header
holds the palettes; the game tints the indexes at runtime, so only indexes change here: 1 is the dark outline,
2-15 the fill ramp.

Only the character that differs in Simplified is redrawn: 護 -> 护, 艦 -> 舰, 載 -> 载. The kept characters
(援, 防, 搭) keep their stock pixels. Each word's render settings were fitted to the stock word with HarmonyOS
Sans SC Regular (size, horizontal stretch, italic shear, weight and pen origin), so the new character sits on
the old one's em box. Its outline is the stock rule: a ring grown from the fill (``ring``: extra stroke and
coverage threshold, fitted the same way) and at least one pixel all round. 搭載 lies over the ▼ carry arrow;
the arrow under the old text is restored from its mirror half (the arrow is symmetric about x = 36).

Simplified cells go into config/assets/vt1-map-marker-zh.json; the Traditional overlay copy has no cells
(援護 / 艦防 / 搭載 are already Traditional). Rerun after changing a word or a setting:

  python3 tools/author_map_marker_cells.py [--preview DIR]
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
from srwz.iso9660 import member_map, scan_iso9660  # noqa: E402
from srwz.map_marker_atlas import CONFIG, HEADER, SIZE  # noqa: E402

SC_CONFIG = ROOT / CONFIG
TC_CONFIG = ROOT / 'config/zh-hant/overlay' / CONFIG
FONT_LOCK = ROOT / 'config/fonts/harmonyos-sans-sc.lock.json'
SOURCE = ROOT / 'build/iso/sources/original.iso'
SLPS, VT1_TABLE, CHUNK = 'SLPS_258.87', 0x3F8680, 7      # Original: table in the executable, chunk 7
S, PAD, MARGIN = 4, 40, 48                                  # supersampling and canvas margins (supersampled px)

# box = rows/columns the word owns (y0, y1, x0, x1); old/new = stock and Simplified word; replace = index of the
# character that changes. P (px), sx (horizontal stretch), k (shear, px per row), sw (weight), trk (tracking),
# ox/oy (top-left of the stock word's ink) were fitted to the stock word; ring = (extra weight, threshold).
WORDS = [
    dict(id='support', box=(96, 121, 0, 64), old='援護', new='援护', replace=1,
         fit=dict(P=21.0, sx=1.3, k=0.25, sw=0.3, trk=-1, ox=2.5, oy=2.5), ring=(1.4, 0.1)),
    dict(id='ship-defense', box=(120, 145, 0, 64), old='艦防', new='舰防', replace=0,
         fit=dict(P=21.0, sx=1.3, k=0.2, sw=0.3, trk=0, ox=2.75, oy=1.75), ring=(1.4, 0.2)),
    # The text ends at column 35; the arrow (columns 25-47, rows 150-187) continues under it.
    dict(id='carry', box=(159, 189, 0, 48), old='搭載', new='搭载', replace=1, arrow_axis=36, text_right=35,
         fit=dict(P=17.0, sx=1.0, k=0.0, sw=0.3, trk=-2, ox=3.0, oy=3.0), ring=(1.2, 0.5)),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def z(data: bytes) -> str:
    return base64.b64encode(zlib.compress(data, 9)).decode('ascii')


def stock_atlas() -> bytes:
    members = member_map(scan_iso9660(SOURCE))
    with SOURCE.open('rb') as f:
        def read(name):
            m = members[name]; f.seek(m.extent_lba * 2048); return f.read(m.size)
        exe, vt1 = read(SLPS), read('DATA/VT1.BIN')
    a, b = struct.unpack_from('<2I', exe, VT1_TABLE - 0x100000 + 0x1A80 + 4 * CHUNK)
    data = decode_production(vt1[a:b]).output
    if len(data) != SIZE:
        raise SystemExit('marker atlas size drift')
    return data


def indexes(data: bytes) -> np.ndarray:
    px = np.frombuffer(data[HEADER:HEADER + 32768], np.uint8)
    out = np.empty(65536, np.uint8); out[0::2] = px & 15; out[1::2] = px >> 4
    return out.reshape(256, 256).astype(int)


def dilate(mask: np.ndarray) -> np.ndarray:
    p = np.pad(mask, 1)
    return np.max([p[dy:dy + mask.shape[0], dx:dx + mask.shape[1]] for dy in range(3) for dx in range(3)], 0)


def smooth(c: np.ndarray) -> np.ndarray:
    p = np.pad(c, 2)
    return np.mean([p[dy:dy + c.shape[0], dx:dx + c.shape[1]] for dy in range(5) for dx in range(5)], 0)


def coverage(font: Path, ref: str, text: str, chars, fit: dict, w: int, h: int, weight: float) -> np.ndarray:
    """Coverage (0-1) of ``text``'s characters ``chars`` placed where the fitted stock word ``ref`` lies."""
    f = ImageFont.truetype(str(font), int(round(fit['P'] * S)))
    size = (int(w * S / fit['sx']) + 600, h * S + 600)

    def draw(word, which, sw):
        im = Image.new('L', size, 0); d = ImageDraw.Draw(im); x = 200
        for i, ch in enumerate(word):
            if i in which:
                d.text((x, 200), ch, font=f, fill=255, stroke_width=int(round(sw * S)), stroke_fill=255)
            x += f.getlength(ch) + fit['trk'] * S / fit['sx']
        return im
    bb = draw(ref, range(len(ref)), fit['sw']).getbbox()
    im = draw(text, set(chars), weight).crop((bb[0] - PAD, bb[1] - PAD, bb[2] + PAD, bb[3] + PAD))
    im = im.resize((int(round(im.width * fit['sx'])), im.height), Image.BILINEAR)
    k, bottom = fit['k'], PAD + bb[3] - bb[1] - 1           # shear about the word's bottom ink row
    im = im.transform((im.width + 2 * MARGIN + int(k * im.height), im.height), Image.AFFINE,
                      (1, k, -MARGIN - k * bottom, 0, 1, 0), Image.BILINEAR)
    canvas = Image.new('L', (w * S, h * S), 0)
    canvas.paste(im, (int(round(fit['ox'] * S - PAD * fit['sx'] - MARGIN)), int(round(fit['oy'] * S - PAD))))
    return np.asarray(canvas, float).reshape(h, S, w, S).mean((1, 3)) / 255


def ramp(c: np.ndarray) -> np.ndarray:
    v = np.rint(1 + c * 14).astype(int)
    v[c < 0.07] = 0
    return v


def compose(word: dict, atlas: np.ndarray, font: Path) -> np.ndarray:
    y0, y1, x0, x1 = word['box']
    stock = atlas[y0:y1, x0:x1]
    h, w = stock.shape
    fit, (extra, threshold) = word['fit'], word['ring']
    r, k = word['replace'], 1 - word['replace']
    old, new = word['old'], word['new']
    keep_fill_c, old_fill_c = (coverage(font, old, old, [i], fit, w, h, fit['sw']) for i in (k, r))
    keep_ring_c, old_ring_c = (coverage(font, old, old, [i], fit, w, h, fit['sw'] + extra) for i in (k, r))
    new_fill = ramp(coverage(font, old, new, [r], fit, w, h, fit['sw']))
    new_ring_c = coverage(font, old, new, [r], fit, w, h, fit['sw'] + extra)
    # The stock word's footprint; outside it every pixel stays as it is.
    text = dilate((keep_ring_c >= threshold) | (old_ring_c >= threshold) | (keep_fill_c >= 0.02) | (old_fill_c >= 0.02))
    if 'text_right' in word:
        text &= np.arange(w)[None, :] <= word['text_right'] - x0
    # Stock pixels of the kept character: those nearer its own render than the replaced one's.
    keep_fill = (stock >= 2) & text & (smooth(keep_fill_c) >= smooth(old_fill_c))
    keep_ring = (stock == 1) & text & (smooth(keep_ring_c) >= smooth(old_ring_c))
    out = stock.copy()
    if 'arrow_axis' in word:
        axis = word['arrow_axis'] - x0
        for y, x in zip(*np.where(text)):
            out[y, x] = stock[y, 2 * axis - x] if 0 <= 2 * axis - x < w else 0
    else:
        out[text] = 0
    out[keep_ring | (((new_ring_c >= threshold) | dilate(new_fill >= 2)) & (new_fill < 2))] = 1
    out[keep_fill] = stock[keep_fill]
    ink = new_fill >= 2
    out[ink] = np.maximum(np.where(keep_fill, stock, 0), new_fill)[ink]
    out[dilate(out >= 2) & (out == 0)] = 1
    result = atlas.copy()
    result[y0:y1, x0:x1] = out
    return result


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--preview', type=Path, help='write a stock/new PNG here')
    a = p.parse_args()
    lock = json.loads(FONT_LOCK.read_text())['font']
    font = ROOT / lock['path']
    if sha(font.read_bytes()) != lock['sha256']:
        raise SystemExit('font drift: ' + lock['path'])
    data = stock_atlas()
    stock = indexes(data)
    atlas = stock
    cells = []
    for word in WORDS:
        atlas = compose(word, atlas, font)
        y0, y1, x0, x1 = word['box']
        changed = np.argwhere(atlas[y0:y1, x0:x1] != stock[y0:y1, x0:x1])
        (cy0, cx0), (cy1, cx1) = changed.min(0) + (y0, x0), changed.max(0) + (y0 + 1, x0 + 1)
        before = stock[cy0:cy1, cx0:cx1].astype(np.uint8).tobytes()
        after = atlas[cy0:cy1, cx0:cx1].astype(np.uint8).tobytes()
        cells.append(dict(id=word['id'], rect=[int(cx0), int(cy0), int(cx1 - cx0), int(cy1 - cy0)],
                          text={'ja': word['old'], 'sc': word['new']},
                          before_sha256=sha(before), after_sha256=sha(after),
                          before_zlib_base64=z(before), after_zlib_base64=z(after),
                          glyph=dict(font=lock['path'], font_sha256=lock['sha256'], replaced_character=word['replace'],
                                     fit=word['fit'], ring=list(word['ring']))))
    doc = dict(schema_version=1,
               note='Tactical-map marker atlas (援護/艦防/搭載). Written by tools/author_map_marker_cells.py.',
               chunks={'original': 7, 'best': 7, 'sp': 8}, size=SIZE, header_sha256=sha(data[:HEADER]),
               stock_sha256=sha(data), cells=cells)
    SC_CONFIG.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n')
    TC_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    TC_CONFIG.write_text(json.dumps({**doc, 'note': doc['note'] + ' Traditional: the stock words are right.',
                                     'cells': []}, ensure_ascii=False, indent=2) + '\n')
    if a.preview:
        y0, y1 = 94, 190
        im = np.concatenate([stock[y0:y1, :100], np.full((y1 - y0, 2), 8), atlas[y0:y1, :100]], 1) * 17
        Image.fromarray(im.astype(np.uint8)).resize((im.shape[1] * 6, im.shape[0] * 6), Image.NEAREST).save(a.preview)
    print(json.dumps([(c['id'], c['rect']) for c in cells], ensure_ascii=False))


if __name__ == '__main__':
    main()
