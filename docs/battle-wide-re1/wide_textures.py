"""Texels at a layer's cut edge, read the way emit_sprite and bind_texture use
the two TIM2 packs of one resource (group 0: 8-bit, group 1: 4-bit).

Decoding follows srwz-community-web/scripts/export_unit_art.py, which renders
battle sprites from the same packs: PSMT8 / row-major-page PSMT4 unswizzle,
CSM1 palette order, 256-colour banks selected by palette & 7 for both
formats and 4-bit rows by palette >> 3 within the bank. Alpha 0x80 is 1.0. Only the source rectangle given by du, dv,
u, v is read (explicit UV endpoints and mode-1 region masks are not modelled).
"""

from functools import lru_cache

from srwz.psmt4 import _stored_location
from srwz.tim2 import parse_tim2
from srwz.tim2_writeback import _csm1_palette_offset, _psmt8_stored_offset


def pictures_at(data, at):
    """The pictures of the pack there. TWP 183 to 185 name one more than they hold."""
    for count in range(int.from_bytes(data[at + 6 : at + 8], "little"), 0, -1)[:2]:
        try:
            return parse_tim2(data[: at + 6] + count.to_bytes(2, "little") + data[at + 8 :], offset=at).pictures
        except ValueError:
            pass


class Textures:
    def __init__(self, data):
        self.packs = {}
        at = data.find(b"TIM2")
        while at >= 0:
            pictures = pictures_at(data, at)
            if not pictures:
                at = data.find(b"TIM2", at + 4)
                continue
            owner = pictures[0]
            if owner.image_type in (4, 5) and owner.image_type not in self.packs:
                clut = data[
                    owner.offset + owner.header_size + owner.image_size
                    : owner.offset + owner.total_size
                ]
                self.packs[owner.image_type] = (data, pictures, clut)
            # A last picture can name a palette it does not have (TCI 19 and 20).
            last = pictures[-1]
            at = data.find(b"TIM2", last.offset + last.header_size + last.image_size)
        self.colours = lru_cache(maxsize=None)(self._colours)

    def index(self, kind, picture, x, y):
        """One texel's palette index, located with the stored-layout formulas
        that unswizzle_psmt8 / unswizzle_psmt4(row_major_pages=True) invert."""
        data, pictures, _ = self.packs[kind]
        p = pictures[picture]
        base = p.offset + p.header_size
        x, y = min(max(x, 0), p.width - 1), min(max(y, 0), p.height - 1)
        if kind == 5:
            return data[base + _psmt8_stored_offset(x, y, p.width)]
        offset, nibble = _stored_location(x, y, p.width, p.height, row_major_pages=True)
        return (data[base + offset] >> (4 * nibble)) & 15

    def _colours(self, kind, palette):
        _, _, clut = self.packs[kind]
        # emit_sprite uploads palettes[palette & 7] (1024 bytes each, from
        # bind_texture) for both formats; a 4-bit texture then reads the
        # 16-entry row CSA = palette >> 3 of that bank.
        bank = (palette & 7) * 256
        if kind == 5:
            entries = [bank + _csm1_palette_offset(i) for i in range(256)]
        else:
            row = (palette >> 3) * 16
            entries = [bank + _csm1_palette_offset((row + i) & 255) for i in range(16)]
        if (max(entries) + 1) * 4 > len(clut):
            return None
        return [tuple(clut[4 * e : 4 * e + 4]) for e in entries]
