"""Episode intro-card atlas (第N話 / 最終話): frozen Simplified cells (tools/author_vt1_intro_cells.py).

The atlas is one LZ piece of the stage-title group: VT1 chunk 8, piece 5 on Original and BEST, chunk 9 piece 4
on the Special Disc (the stage-title writers keep every piece offset, so the slots are fixed). It decodes to
202,496 bytes holding two TIM2 records:

* 512x256 4-bit pictures, stored PSMT4 with row-major pages. Picture 0 holds 最終話 (top left), picture 1 the
  final-episode tagline. Picture 2 (effect sprites) is the only part that differs on the Special Disc.
* a 416x24 4-bit linear strip (low nibble first): digits 0-9, 第 and 話, from which the card spells 第N話.

Only indexes inside the frozen cells change; everything else must stay as on the stock disc.
"""
from __future__ import annotations

import base64
import hashlib
import json
import zlib
from pathlib import Path

CONFIG = 'config/assets/vt1-intro-atlas-zh.json'
SIZE = 202496
SURFACES = {
    # name: (image offset in the decoded piece, width, height, storage)
    'picture-0': (48 + 48, 512, 256, 'psmt4'),
    'picture-1': (66144 + 48, 512, 256, 'psmt4'),
    'strip': (197328 + 48, 416, 24, 'linear'),
}


def sha(data) -> str:
    return hashlib.sha256(data).hexdigest()


def load(root: Path) -> tuple[bytes, dict]:
    raw = (root / CONFIG).read_bytes()
    doc = json.loads(raw)
    if doc.get('schema_version') != 1 or doc.get('size') != SIZE:
        raise ValueError('intro atlas config schema drift')
    return raw, doc


def logical(decoded: bytes, surface: str) -> bytearray:
    from .psmt4 import unswizzle_psmt4
    offset, w, h, storage = SURFACES[surface]
    image = decoded[offset:offset + w * h // 2]
    if storage == 'psmt4':
        return bytearray(unswizzle_psmt4(image, w, h, row_major_pages=True))
    return bytearray(v for b in image for v in (b & 15, b >> 4))


def stored(indexes: bytes, surface: str) -> bytes:
    from .psmt4 import swizzle_psmt4
    _offset, w, h, storage = SURFACES[surface]
    if storage == 'psmt4':
        return swizzle_psmt4(bytes(indexes), w, h, row_major_pages=True)
    return bytes(indexes[i] | indexes[i + 1] << 4 for i in range(0, len(indexes), 2))


def apply_intro(decoded: bytes, root: Path, *, reverse=False, strict=False) -> tuple[bytes, dict]:
    raw, doc = load(root)
    if len(decoded) != SIZE:
        raise ValueError('intro atlas size drift')
    out = bytearray(decoded)
    planes = {}
    for cell in doc['cells']:
        surface = cell['surface']
        if surface not in SURFACES:
            raise ValueError('intro atlas surface drift: ' + cell['id'])
        _offset, sw, sh, _storage = SURFACES[surface]
        x, y, w, h = cell['rect']
        if not (0 <= x < x + w <= sw and 0 <= y < y + h <= sh):
            raise ValueError('intro atlas cell bounds')
        before, after = (zlib.decompress(base64.b64decode(cell[k + '_zlib_base64'], validate=True)) for k in ('before', 'after'))
        if (len(before) != w * h or len(after) != w * h or sha(before) != cell['before_sha256']
                or sha(after) != cell['after_sha256'] or max(before + after) > 15):
            raise ValueError('intro atlas frozen cell drift: ' + cell['id'])
        plane = planes.setdefault(surface, logical(decoded, surface))
        positions = [yy * sw + xx for yy in range(y, y + h) for xx in range(x, x + w)]
        current = bytes(plane[i] for i in positions)
        if current not in (before, after) or (strict and current != after):
            raise ValueError('intro atlas cell preimage drift: ' + cell['id'])
        for i, v in zip(positions, before if reverse else after):
            plane[i] = v
    for surface, plane in planes.items():
        offset, w, h, _storage = SURFACES[surface]
        out[offset:offset + w * h // 2] = stored(plane, surface)
    return bytes(out), dict(config_sha256=sha(raw), cells=[c['id'] for c in doc['cells']])


def rewrite_intro_group(group: bytes, root: Path, edition: str) -> tuple[bytes, dict]:
    """Apply the cells to the atlas piece of one stage-title group; the group size and piece slots are kept."""
    from .codec import decode_production, reencode_changed_suffix
    _raw, doc = load(root)
    piece = doc['pieces'][edition]
    a, b = piece['start'], piece['end']
    if len(group) != piece['group_size']:
        raise ValueError('intro atlas group size drift')
    slot = group[a:b]
    old = decode_production(slot)
    if any(slot[old.consumed:]):
        raise ValueError('intro atlas slot padding is nonzero')
    if sha(old.output) != piece['stock_sha256']:
        raise ValueError('intro atlas stock piece drift')
    data, report = apply_intro(old.output, root)
    report.update(edition=edition, piece=piece['index'], slot=len(slot), source_encoded_size=old.consumed)
    if data == old.output:
        return group, dict(report, changed=False, output_encoded_size=old.consumed)
    packed = reencode_changed_suffix(slot[:old.consumed], data, strategy='rust-maximum',
                                     max_output_size=len(slot), original_result=old)
    again = decode_production(packed)
    if len(packed) > len(slot) or again.consumed != len(packed) or again.output != data:
        raise ValueError('intro atlas codec round trip or slot overflow')
    if apply_intro(again.output, root, strict=True)[0] != data:
        raise ValueError('intro atlas verification failed')
    out = group[:a] + packed + bytes(len(slot) - len(packed)) + group[b:]
    return out, dict(report, changed=True, output_encoded_size=len(packed), decoded_sha256=sha(data),
                     group_sha256=sha(out))


def verify_intro_group(group: bytes, root: Path, edition: str) -> dict:
    """Check a stage-title group whose atlas piece this step rewrote: the pieces before the first title (less the
    atlas slot) are stock, and the atlas slot decodes to the stock atlas with every cell drawn."""
    from .codec import decode_production
    _raw, doc = load(root)
    piece = doc['pieces'][edition]
    a, b, t = piece['start'], piece['end'], piece['title_start']
    if len(group) != piece['group_size'] or sha(group[:a] + group[b:t]) != piece['untouched_sha256']:
        raise ValueError('intro atlas group: untouched pieces drift')
    slot = group[a:b]
    now = decode_production(slot)
    if any(slot[now.consumed:]):
        raise ValueError('intro atlas slot padding is nonzero')
    stock, report = apply_intro(now.output, root, reverse=True, strict=True)
    if sha(stock) != piece['stock_sha256']:
        raise ValueError('intro atlas piece drift outside the cells')
    return dict(report, edition=edition, piece=piece['index'], decoded_sha256=sha(now.output))
