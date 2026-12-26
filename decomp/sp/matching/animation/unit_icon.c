#include "icon_cache.h"

/* Keep the base of the frame field on the right. MWCC hoists the
 * address of the field and reloads it after the first writes to dst. */
#define ICON_SLOT(i)                                                           \
  (*(s16 *)((i) * sizeof(CacheIcon) + (u8 *)&icon_cache[0].frame))

/* 00174320. The low four bits select the 48-pixel row. The higher
 * bits choose the image page. Palette pages serve four slots each. */
int get_tile(int id, Tile *dst) {
  int i;
  int key;
  id = (u16)id;
  key = unit_icons[id];
  for (i = 0; i < 256; i++) {
    if (key == icon_cache[i].id) {
      int slot = ICON_SLOT(i);
      dst->x = 0;
      dst->y = (slot & 15) * 48;
      dst->width = 32;
      dst->height = 48;
      if (icon_wide[id].wide)
        dst->extra = 14;
      else
        dst->extra = 10;
      dst->base = 6784 + (slot >> 4) * 192;
      dst->palette = 6720 + ICON_SLOT(i) * 64 / 256;
      dst->offset = (ICON_SLOT(i) & 3) * 2;
      dst->attr = 0;
      dst->columns = 2;
      dst->format = 20;
      dst->tw = 7;
      dst->th = 10;
      if (icon_wide[id].wide)
        dst->width *= 2;
      dst->right = dst->x + dst->width;
      return 0;
    }
  }
  return 1;
}
