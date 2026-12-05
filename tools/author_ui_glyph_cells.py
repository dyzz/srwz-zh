#!/usr/bin/env python3
"""Author the KVMDATA glyph cells that replace leftover Japanese UI words (2026-12-04, first batch).

Each cell is redrawn whole inside its original rectangle with HarmonyOS Sans SC Regular, the
indices scaled to the cell's own grayscale ramp (index = coverage x top index; the CLUT is not touched).
The game samples these cells through unchanged KVPDATA records (page 4) or fixed code UVs
(chunk 11, the stage-clear ticker), so only pixels change.

Simplified cells go into config/assets/ui-text-clarity.json, Traditional cells into its overlay copy
config/zh-hant/overlay/config/assets/ui-text-clarity.json (Taiwan and Hong Kong share it). A word that
is already correct in a language gets no cell there. tools/zh_hant/author_textures.py keeps cells that
carry a ``glyph`` record as they are. Rerun this tool after changing a word or a render setting:

  python3 tools/author_ui_glyph_cells.py [--preview DIR]
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from srwz.imagemagick import render_grayscale_text_mask, require_imagemagick  # noqa: E402
from srwz.iso9660 import member_map, scan_iso9660  # noqa: E402

SC_CONFIG = ROOT / 'config/assets/ui-text-clarity.json'
TC_CONFIG = ROOT / 'config/zh-hant/overlay/config/assets/ui-text-clarity.json'
FONT_LOCK = ROOT / 'config/fonts/harmonyos-sans-sc.lock.json'
SOURCES = {'original': ROOT / 'build/iso/sources/original.iso',
           'sp': ROOT / 'build/iso/sources/Super Robot Taisen Z - Special Disc [J].iso'}
MEMBER = 'KURODATA/KVMDATA.BIN'
CHUNK11 = {'original': 335984, 'sp': 336000}           # stage-clear ticker chunk (not on the 33344-byte stride)

# id, page, rect, {language: text}, render settings. ``canvas`` draws wider than the cell and keeps the
# right part (the 確定 cell leaves column 160 to the neighbouring "Sub" cell, which samples it). A list
# ``fill_stroke_width`` gives one weight per character: each character is drawn with the others replaced by
# U+3000 (same advance) and the masks are merged by maximum, which equals the whole-string render.
CELLS = [
    dict(id='confirm', page=4, rect=(161, 32, 47, 24), canvas=(160, 48), text={'sc': '确定'},
         point_size=21, fill_stroke_width=0.6, top=14),
    dict(id='attack-strike', page=4, rect=(112, 176, 16, 16), text={'sc': '击', 'tc': '擊'},
         point_size={'sc': 15, 'tc': 16}, fill_stroke_width={'sc': 0.6, 'tc': 0}, top=12),
    dict(id='graviton-critical', page=4, rect=(136, 208, 88, 16), text={'sc': '重力子临界'},
         point_size=16, fill_stroke_width=0.8, spacing=1, top=15),
    # 完了 is the 0 state of the charge-weapon counter (block 435; FUN 0x3b8030 draws N ターン / 完了 / MOON / チャージ
    # for values >0 / 0 / -1 / -2); チャージ and ターン are already 充能 and 回合.
    dict(id='charge-complete', page=4, rect=(96, 208, 40, 16), text={'sc': '完成', 'tc': '完成'},
         point_size=16, fill_stroke_width=0.8, spacing=1, top=15),
    # 出撃済 (block 836) is stored turned 90 degrees counter-clockwise; FUN 0x2400a0 draws it upright and sheared at
    # 0x241248 in the squad-formation bottom bar ("←出撃済") while the selected squad is deployed (squad +0x14 bit 2).
    # ``rotate='ccw'`` renders the word upright on a (h x w) canvas and turns it into the cell.
    # The game draws the cell as a parallelogram: upright row v lands floor((v - 1) / 6) px further left (steps at rows
    # 7, 13, 19; runner-measured 2026-12-04). That is what makes the stock Mincho look italic, but it breaks straight
    # sans strokes into stairs. ``undo_draw_steps=(6, 1)`` pre-shifts each row right by (v - 1) // 6 so the steps
    # cancel, and ``shear`` (applied on the 4x supersampled mask, so the slant is antialiased) draws the italic at
    # the stock slant of 1 px per 6 rows (atan 1/6 = 9.46 degrees) instead.
    dict(id='squad-deployed', page=7, rect=(136, 152, 24, 64), rotate='ccw', text={'sc': '已出击', 'tc': '已出擊'},
         point_size=18, fill_stroke_width={'sc': 0.8, 'tc': [0.8, 0.8, 0.3]}, spacing=1, shear=9.46,
         undo_draw_steps=(6, 1), top=15, halo=1),
    dict(id='combine', page=4, rect=(208, 64, 47, 24), text={'tc': '合體'},
         point_size=21, fill_stroke_width=0.5, dy=-1, top=15, halo=1),
    dict(id='ticker-episode', page=11, rect=(20, 2, 21, 20), text={'sc': '话'},
         point_size=17, fill_stroke_width=0.8, top=15),
    # Traditional 擊/隊 are drawn at weight 0: at 0.6 their strokes merge once the game magnifies the ticker 1.25x.
    dict(id='ticker-sortie', page=11, rect=(67, 26, 38, 20), text={'sc': '出击', 'tc': '出擊'},
         point_size=17, fill_stroke_width={'sc': 0.8, 'tc': [0.6, 0]}, spacing=1, shear=15, top=15),
    dict(id='ticker-squad', page=11, rect=(105, 26, 39, 20), text={'sc': '小队', 'tc': '小隊'},
         point_size=17, fill_stroke_width={'sc': 0.8, 'tc': [0.6, 0]}, spacing=1, shear=15, top=15),
    # Special Disc battle viewer only (2026-12-04). 戦 is the small 戦防 tab (block 1402); page 8 holds the support
    # labels (援護, 攻撃, 防御, 戦艦 in blocks 1301-1306), the 戦闘開始 button, the robot filter (全種 1310, 分類 1300)
    # and the 量産 tag. 援護/攻撃/戦闘開始 were left as drawn on 2026-11-10 and redrawn on the user's word on
    # 2026-12-04; 再 is the same character in every language. 量産 owns columns 0-33 only: the "]" at 35-38 stays.
    # The 24-row labels start on row 3 like the stock ones (dy=2): ink on rows 1-2 breaks the button and box
    # borders drawn over the top of the cell.
    dict(id='viewer-battle-start', page=8, rect=(88, 16, 88, 24), editions=('sp',), text={'sc': '战斗开始', 'tc': '戰鬥開始'},
         point_size=20, fill_stroke_width={'sc': 1.0, 'tc': [1.0, 0.5, 0.8, 1.0]}, dx=1, dy=2, top=15),
    dict(id='viewer-support', page=8, rect=(16, 40, 48, 24), editions=('sp',), text={'sc': '援护'},
         point_size=20, fill_stroke_width=1.0, dy=2, top=15),
    dict(id='viewer-attack', page=8, rect=(64, 40, 48, 24), editions=('sp',), text={'sc': '攻击', 'tc': '攻擊'},
         point_size=20, fill_stroke_width={'sc': 1.0, 'tc': [1.0, 0.5]}, dy=2, top=15),
    dict(id='viewer-mass-production', page=8, rect=(152, 112, 34, 16), editions=('sp',), text={'sc': '量产', 'tc': '量產'},
         point_size=16, fill_stroke_width={'sc': 0.6, 'tc': [0.6, 0.4]}, top=15),
    dict(id='viewer-battleship-tab', page=4, rect=(96, 192, 16, 16), editions=('sp',), text={'sc': '战', 'tc': '戰'},
         point_size={'sc': 15, 'tc': 16}, fill_stroke_width={'sc': 0.6, 'tc': 0.4}, top=12),
    dict(id='viewer-battleship', page=8, rect=(184, 40, 48, 24), editions=('sp',), text={'sc': '战舰', 'tc': '戰艦'},
         point_size=20, fill_stroke_width={'sc': 1.0, 'tc': [1.0, 0.5]}, dy=2, top=15),
    dict(id='viewer-defense', page=8, rect=(112, 40, 48, 24), editions=('sp',), text={'tc': '防禦'},
         point_size=20, fill_stroke_width=[1.0, 0.5], dy=2, top=15),
    dict(id='viewer-all-types', page=8, rect=(24, 176, 40, 16), editions=('sp',), text={'sc': '全种'},
         point_size=16, fill_stroke_width=0.6, top=15),
    dict(id='viewer-category', page=8, rect=(88, 232, 40, 23), editions=('sp',), text={'sc': '分类'},
         point_size=18, fill_stroke_width=0.8, top=15, halo=2),
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def z(data: bytes) -> str:
    return base64.b64encode(zlib.compress(data, 9)).decode('ascii')


def pick(value, language):
    return value[language] if isinstance(value, dict) else value


def stock_kvmdata(edition: str) -> bytes:
    iso = SOURCES[edition]
    member = member_map(scan_iso9660(iso))[MEMBER]
    with iso.open('rb') as f:
        f.seek(member.extent_lba * 2048)
        return f.read(member.size)


def chunk_start(cell, edition):
    return CHUNK11[edition] if cell['page'] == 11 else cell['page'] * 33344


def cell_pixels(kvm: bytes, start: int, rect) -> bytes:
    x, y, w, h = rect
    base = start + 64
    return bytes((kvm[base + (yy * 256 + xx) // 2] >> ((xx % 2) * 4)) & 15 for yy in range(y, y + h) for xx in range(x, x + w))


def dilate(on, w, h):
    return [any(on[(y + dy) * w + x + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                if 0 <= y + dy < h and 0 <= x + dx < w) for y in range(h) for x in range(w)]


def render(cell, language, font: Path) -> tuple[bytes, dict]:
    x, y, w, h = cell['rect']
    turned = cell.get('rotate') == 'ccw'
    if turned:
        w, h = h, w                                  # draw upright, then turn into the stored cell
    cx, cw = cell.get('canvas', (x, w))
    settings = dict(text=cell['text'][language], point_size=pick(cell['point_size'], language),
                    fill_stroke_width=pick(cell['fill_stroke_width'], language), spacing=cell.get('spacing', 0),
                    shear=cell.get('shear', 0), dx=cell.get('dx', 0), dy=cell.get('dy', 0), top=cell['top'],
                    halo=cell.get('halo', 0), rotate=cell.get('rotate'))
    if 'undo_draw_steps' in cell:
        settings['undo_draw_steps'] = list(cell['undo_draw_steps'])
    def draw(text, weight):
        return render_grayscale_text_mask(require_imagemagick(), font, text, width=cw, height=h,
                                          point_size=settings['point_size'], stroke_gray='black', stroke_width=0,
                                          fill_stroke_width=weight, character_spacing=settings['spacing'],
                                          italic_shear_degrees=settings['shear'], supersample_factor=4,
                                          horizontal_offset=settings['dx'], vertical_offset=settings['dy'])
    weights = settings['fill_stroke_width']
    if isinstance(weights, list):
        text = settings['text']
        if len(weights) != len(text):
            raise SystemExit(f"{cell['id']} {language}: one weight per character")
        parts = [draw(''.join(ch if k == i else '\u3000' for k, ch in enumerate(text)), wt)
                 for i, wt in enumerate(weights)]
        mask = bytes(max(col) for col in zip(*parts))
    else:
        mask = draw(settings['text'], weights)
    skip = x - cx
    if any(mask[r * cw + k] for r in range(h) for k in range(skip)):
        raise SystemExit(f"{cell['id']}: ink outside the owned columns")
    idx = [round(mask[r * cw + skip + k] * settings['top'] / 255) for r in range(h) for k in range(w)]
    if 'undo_draw_steps' in cell:                    # pre-shift row r right by (r - phase) // period (see the cell note)
        period, phase = cell['undo_draw_steps']
        rows = []
        for r in range(h):
            row, n = idx[r * w:(r + 1) * w], (r - phase) // period
            if any(row[w - n:] if n > 0 else row[:-n]):
                raise SystemExit(f"{cell['id']}: row {r} would lose ink when undoing the draw steps")
            rows += ([0] * n + row[:w - n]) if n >= 0 else (row[-n:] + [0] * -n)
        idx = rows
    if turned:                                       # counter-clockwise: stored (c, r) = upright (w - 1 - r, c)
        idx = [idx[c * w + (w - 1 - r)] for r in range(w) for c in range(h)]
        w, h = h, w
    for _ in range(settings['halo']):                  # dark ring (index 1) around the glyph, as the stock cell has
        ring = dilate([v >= 2 for v in idx], w, h)
        idx = [1 if (r and v == 0) else v for v, r in zip(idx, ring)]
    out = bytes(idx)
    if not all(any(lo <= v <= hi for v in out) for lo, hi in ((1, 7), (8, 15))):
        raise SystemExit(f"{cell['id']} {language}: rendered cell lacks an edge or fill layer")
    return out, settings


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--preview', type=Path, help='write stock/new PNG pairs here (needs Pillow)')
    a = p.parse_args()
    lock = json.loads(FONT_LOCK.read_text())['font']
    font = ROOT / lock['path']
    if sha(font.read_bytes()) != lock['sha256']:
        raise SystemExit('font drift: ' + lock['path'])
    stock = {e: stock_kvmdata(e) for e in SOURCES}
    docs = {'sc': json.loads(SC_CONFIG.read_text()), 'tc': json.loads(TC_CONFIG.read_text())}
    ids = {c['id'] for c in CELLS}
    previews = []
    for language, doc in docs.items():
        for edition, profile in doc['profiles'].items():
            kvm = stock[edition]
            if len(kvm) != profile['size']:
                raise SystemExit(f'{edition}: KVMDATA size differs from the clarity profile')
            profile['cells'] = [c for c in profile['cells'] if c['id'] not in ids]
            for cell in CELLS:
                if language not in cell['text'] or edition not in cell.get('editions', (edition,)):
                    continue
                start = chunk_start(cell, edition)
                chunk = kvm[start:start + 33344]
                if chunk[:4] != b'TIM2':
                    raise SystemExit(f"{edition}: no TIM2 at chunk offset {start}")
                before = cell_pixels(kvm, start, cell['rect'])
                after, settings = render(cell, language, font)
                entry = dict(id=cell['id'], page=cell['page'], rect=list(cell['rect']))
                if cell['page'] == 11:
                    entry['chunk_offset'] = start
                entry.update(container_sha256=sha(chunk[:64] + chunk[64 + 32768:]), before_sha256=sha(before),
                             after_sha256=sha(after), before_zlib_base64=z(before), after_zlib_base64=z(after),
                             glyph=dict(font=lock['path'], font_sha256=lock['sha256'], source='stock pixels of the '
                                        'Japanese disc', **settings))
                profile['cells'].append(entry)
                previews.append((f"{language}-{edition}-{cell['id']}", cell['rect'], before, after))
    for language, path in (('sc', SC_CONFIG), ('tc', TC_CONFIG)):
        path.write_text(json.dumps(docs[language], ensure_ascii=False, indent=2) + '\n')
    if a.preview:
        from PIL import Image
        a.preview.mkdir(parents=True, exist_ok=True)
        for name, (_, _, w, h), before, after in previews:
            im = Image.new('L', (w * 2 + 4, h), 40)
            im.paste(Image.frombytes('L', (w, h), bytes(v * 17 for v in before)), (0, 0))
            im.paste(Image.frombytes('L', (w, h), bytes(v * 17 for v in after)), (w + 4, 0))
            im.resize((im.width * 6, im.height * 6), Image.NEAREST).save(a.preview / f'{name}.png')
    print(json.dumps({k: [c['id'] for c in docs[k]['profiles']['original']['cells'] if c['id'] in ids] for k in docs},
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
