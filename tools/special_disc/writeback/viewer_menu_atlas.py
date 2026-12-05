"""SP VT1 pictures written at build time, on top of the frozen text canary.

* VT1 chunk 8, the tactical-map marker atlas: the frozen Simplified 援護/艦防/搭載 cells
  (srwz/map_marker_atlas.py, shared with Original and BEST chunk 7).
* VT1 chunk 9, the stage-title group: piece 4 is the episode intro-card atlas, with the frozen Simplified 话 /
  最终话 cells (srwz/intro_atlas.py, shared with Original and BEST chunk 8 piece 5). It runs after the stage-title
  writer; special_disc/writeback/stage_titles.py accepts that one piece changed.
* VT1 chunk 53 (#185), the battle-viewer menu atlas: the canary still holds the Simplified picture drawn before
  2026-12-04, whose トライ／シングル row was left Japanese. The current picture (indexes + palette, TRI／单机) is
  written over it here. Its preimage is pinned, and once a refreshed canary carries the current picture the step
  changes nothing.

The Traditional build keeps all three: its marker and intro configs have no cells and its viewer-menu config is disabled
(config/zh-hant/overlay), since its canary already holds TRI／單機.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from srwz.codec import decode_production, reencode_changed_suffix
from srwz.intro_atlas import rewrite_intro_group
from srwz.map_marker_atlas import rewrite_marker_stream
from srwz.tim2 import parse_tim2
from srwz.tim2_writeback import swizzle_psmt8, unswizzle_psmt8

CONFIG = 'config/assets/special-disc/vt1-viewer-menu-update.json'
MARKER_CHUNK, INTRO_GROUP = 8, 9


def sha(data) -> str:
    return hashlib.sha256(data).hexdigest()


def _slot(vt1: bytes, table: list[int], index: int) -> tuple[int, int]:
    return table[index], table[index + 1]


def picture_state(decoded: bytes):
    """(logical indexes, RGBA palette) of picture 0 / bank 0 of a PSMT8 TIM2 stream."""
    from build_preview import palette_rgba
    q = parse_tim2(decoded).pictures[0]
    if q.image_type != 5 or q.mipmap_count != 1:
        raise ValueError('viewer menu picture type drift')
    a = q.offset + q.header_size
    logical = unswizzle_psmt8(decoded[a:a + q.image_size], q.width, q.height)
    return np.frombuffer(logical, np.uint8).reshape(q.height, q.width), palette_rgba(decoded, 0, 0, 0)


def digest(indexes: np.ndarray, palette: np.ndarray) -> dict:
    return dict(indexes_sha256=sha(indexes.astype(np.uint8).tobytes()),
                palette_sha256=sha(palette.astype(np.int32).tobytes()))


def apply_sp_vt1_pictures(vt1: bytes, table: list[int], root: Path) -> tuple[bytes, dict]:
    out = bytearray(vt1)
    a, b = _slot(vt1, table, MARKER_CHUNK)
    marker, marker_report = rewrite_marker_stream(bytes(out[a:b]), root)
    out[a:b] = marker
    marker_report.update(chunk_index=MARKER_CHUNK)
    report = dict(map_marker=marker_report)
    a, b = _slot(vt1, table, INTRO_GROUP)
    group, intro_report = rewrite_intro_group(bytes(out[a:b]), root, 'sp')
    out[a:b] = group
    report['intro_atlas'] = dict(intro_report, chunk_index=INTRO_GROUP)

    cfg = json.loads((root / CONFIG).read_bytes())
    if cfg.get('schema_version') != 1:
        raise ValueError('viewer menu config schema drift')
    if not cfg['enabled']:
        report['viewer_menu'] = dict(enabled=False)
        return bytes(out), report
    from build_preview import write_palette
    index = cfg['chunk']
    a, b = _slot(vt1, table, index)
    stored = bytes(out[a:b])
    old = decode_production(stored)
    if any(stored[old.consumed:]):
        raise ValueError('viewer menu slot padding is nonzero')
    kit = root / 'config/assets/special-disc/preview'
    indexes, colours = np.load(kit / cfg['indexes']).astype(np.uint8), np.load(kit / cfg['palette']).astype(np.int32)
    if digest(indexes, colours) != cfg['after']:
        raise ValueError('viewer menu frozen picture drift')
    current, palette = picture_state(old.output)
    state = digest(current, palette)
    report['viewer_menu'] = dict(enabled=True, chunk_index=index, slot=b - a, source_encoded_size=old.consumed)
    if state == cfg['after']:
        report['viewer_menu'].update(changed=False)
        return bytes(out), report
    if state != cfg['before']:
        raise ValueError('viewer menu preimage drift')
    if ((palette[current][..., 3] == 0) != (colours[indexes][..., 3] == 0)).any():
        raise ValueError('viewer menu transparency drift')
    decoded = bytearray(old.output)
    write_palette(decoded, 0, 0, 0, colours)
    q = parse_tim2(bytes(decoded)).pictures[0]
    p = q.offset + q.header_size
    decoded[p:p + q.image_size] = swizzle_psmt8(indexes.tobytes(), q.width, q.height)
    if digest(*picture_state(bytes(decoded))) != cfg['after']:
        raise ValueError('viewer menu write verification failed')
    packed = reencode_changed_suffix(stored[:old.consumed], bytes(decoded), strategy='rust-maximum',
                                     max_output_size=b - a, original_result=old)
    again = decode_production(packed)
    if len(packed) > b - a or again.consumed != len(packed) or again.output != bytes(decoded):
        raise ValueError('viewer menu codec round trip or slot overflow')
    out[a:b] = packed + bytes(b - a - len(packed))
    report['viewer_menu'].update(changed=True, output_encoded_size=len(packed),
                                 changed_pixels=int((current != indexes).sum()))
    return bytes(out), report
