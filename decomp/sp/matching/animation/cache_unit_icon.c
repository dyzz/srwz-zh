#include "icon_cache.h"

/* 00174C10. World operation 34 uses mode 0 to populate missing entries. */
void cache_unit_icon(int id, int mode) {
  int i;
  int key = (s16)unit_icons[id];
  for (i = 0; i < 256; i++) {
    if (key == icon_cache[i].id)
      return;
  }
  if (!mode)
    load_unit_tile((s16)key);
  else
    queue_unit_tile((s16)key);
}
