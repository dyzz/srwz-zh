#include "ak.h"

/* 002FEBE0 */
GsPair *draw_tile(GsPair *out, int id, u32 x, u32 y) {
  Tile t;
  get_tile((u16)id, &t);
  out = gif_tag(out, 14, 1, 0, 0, 0, 0, 8);
  out = gif_ad(out, 63, 0);
  out = gif_ad(out, 66, 68);
  out = gif_ad(out, 6,
               (u64)t.base | ((u64)t.columns << 14) | 0x1300000ULL |
                   ((u64)t.tw << 26) | ((u64)t.th << 30) | 0x400000000ULL |
                   ((u64)t.palette << 37) | 0x2010000000000000ULL);
  out = gif_ad(out, 6,
               (u64)t.base | ((u64)t.columns << 14) | 0x1400000ULL |
                   ((u64)t.tw << 26) | ((u64)t.th << 30) | 0x400000000ULL |
                   ((u64)t.palette << 37) | 0x10000000000000ULL |
                   ((u64)t.offset << 56));
  out = gif_ad(out, 20, 96);
  out = gif_ad(out, 8, 5);
  out = gif_ad(out, 59, 0x8000008080ULL);
  out = gif_ad(out, 71, 0x5000f);
  out = gif_tag(out, 0x43431, 5, 0, 342, 1, 1, 1);
  out = gif_rgba(out, 128, 128, 128, 128);
  out = gif_uv(out, t.x + 1, t.y + 1);
  out = gif_xyz(out, x + 160, y - ((u32)t.height >> 2), 0xffffff, 0);
  out = gif_uv(out, t.x + t.width - 1, t.y + t.height - 1);
  return gif_xyz(out, x + 160 + t.width, y + ((u32)t.height >> 2), 0xffffff, 0);
}
