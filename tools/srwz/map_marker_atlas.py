"""Tactical-map marker atlas (援護 / 艦防 / 搭載): frozen Simplified cells (tools/author_map_marker_cells.py).

The atlas is VT1 chunk 7 on Original and BEST and chunk 8 on the Special Disc: an LZ stream that decodes to a
64-byte palette header and 256x256 4-bit indexes (low nibble first). Only indexes inside the frozen cells
change; the header and every other index must stay as on the stock disc.
"""
from __future__ import annotations

import base64
import hashlib
import json
import zlib
from pathlib import Path

CONFIG = 'config/assets/vt1-map-marker-zh.json'
HEADER, SIZE = 64, 64 + 32768


def sha(data) -> str:
    return hashlib.sha256(data).hexdigest()


def load(root: Path) -> tuple[bytes, dict]:
    raw = (root / CONFIG).read_bytes()
    doc = json.loads(raw)
    if doc.get('schema_version') != 1 or doc.get('size') != SIZE:
        raise ValueError('map marker config schema drift')
    return raw, doc


def apply_marker(decoded: bytes, root: Path, *, reverse=False, strict=False) -> tuple[bytes, dict]:
    raw, doc = load(root)
    if len(decoded) != SIZE or sha(decoded[:HEADER]) != doc['header_sha256']:
        raise ValueError('map marker atlas size or palette drift')
    out = bytearray(decoded)
    for cell in doc['cells']:
        x, y, w, h = cell['rect']
        if not (0 <= x < x + w <= 256 and 0 <= y < y + h <= 256):
            raise ValueError('map marker cell bounds')
        before, after = (zlib.decompress(base64.b64decode(cell[k + '_zlib_base64'], validate=True)) for k in ('before', 'after'))
        if (len(before) != w * h or len(after) != w * h or sha(before) != cell['before_sha256']
                or sha(after) != cell['after_sha256'] or max(before + after) > 15):
            raise ValueError('map marker frozen cell drift: ' + cell['id'])
        positions = [yy * 256 + xx for yy in range(y, y + h) for xx in range(x, x + w)]
        current = bytes((decoded[HEADER + i // 2] >> (i % 2 * 4)) & 15 for i in positions)
        if current not in (before, after) or (strict and current != after):
            raise ValueError('map marker cell preimage drift: ' + cell['id'])
        for i, v in zip(positions, before if reverse else after):
            o, s = HEADER + i // 2, i % 2 * 4
            out[o] = (out[o] & ~(15 << s)) | (v << s)
    return bytes(out), dict(config_sha256=sha(raw), cells=[c['id'] for c in doc['cells']])


def rewrite_marker_stream(stored: bytes, root: Path) -> tuple[bytes, dict]:
    """Apply the cells to one stored chunk slot (stream + zero padding); the slot size is kept."""
    from .codec import decode_production, reencode_changed_suffix
    _raw, doc = load(root)
    old = decode_production(stored)
    if any(stored[old.consumed:]):
        raise ValueError('map marker slot padding is nonzero')
    if sha(old.output) != doc['stock_sha256']:
        raise ValueError('map marker stock atlas drift')
    data, report = apply_marker(old.output, root)
    report.update(slot=len(stored), source_encoded_size=old.consumed)
    if data == old.output:
        return stored, dict(report, changed=False, output_encoded_size=old.consumed)
    packed = reencode_changed_suffix(stored[:old.consumed], data, strategy='rust-maximum',
                                     max_output_size=len(stored), original_result=old)
    again = decode_production(packed)
    if len(packed) > len(stored) or again.consumed != len(packed) or again.output != data:
        raise ValueError('map marker codec round trip or slot overflow')
    if apply_marker(again.output, root, strict=True)[0] != data:
        raise ValueError('map marker verification failed')
    return packed + bytes(len(stored) - len(packed)), dict(report, changed=True, output_encoded_size=len(packed),
                                                          decoded_sha256=sha(data))
