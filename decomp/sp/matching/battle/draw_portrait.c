#include "ak.h"

/* 002FE9C0 */
GsPair *draw_portrait(Portraits *p, GsPair *out, u32 x, u32 y, u32 z) {
  PortraitSlot *slot;
  int u, v;
  if (p->dirty)
    upload_portrait(p);
  slot = portrait_slots;
  slot += p->current;
  u = slot->x * 2;
  v = slot->y * 2;
  out = gif_tag(out, 14, 1, 0, 0, 0, 0, 7);
  out = gif_ad(out, 63, 0);
  out = gif_ad(out, 6,
               (u64)slot->image | 0x661310000ULL | ((u64)slot->palette << 37) |
                   0x2010000000000000ULL);
  out = gif_ad(out, 59, 0x8000000080ULL);
  out = gif_ad(out, 20, 96);
  out = gif_ad(out, 8, 0);
  out = gif_ad(out, 66, 84);
  out = gif_ad(out, 71, 0x5000f);
  out = gif_tag(out, 0x43431, 5, 0, 342, 1, 1, 1);
  out = gif_rgba(out, 128, 128, 128, 128);
  out = gif_uv(out, u, v);
  out = gif_xyz(out, p->x + x, p->y + y, z + p->z, 0);
  out = gif_uv(out, u + 127, v + 127);
  return gif_xyz(out, p->x + x + 96, p->y + y + 48, z + p->z, 0);
}
