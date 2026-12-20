#include "ak.h"

/* 002F4FE0 */
void reset_texture_state(Renderer *r) {
  int i;
  clear_catalog(&r->catalog);
  for (i = 0; i < 19; i++)
    forget_textures(r, i);
}

/* 002F5090 */
void remove_actor(Renderer *r, u8 side, u8 slot) {
  s8 bank = remove_resource(&r->catalog, side, slot);
  if (bank < 0)
    return;
  {
    int id = bank;
    id = (u8)id;
    forget_pages(r, id);
    forget_textures(r, (u8)id);
  }
}

/* 002F5180 */
void release_bank(Renderer *r, u8 side) {
  int i;
  for (i = 0; i < 4; i++) {
    s8 bank = remove_resource(&r->catalog, side, (u8)i);
    if (bank >= 0) {
      int id = bank;
      id = (u8)id;
      forget_pages(r, id);
      forget_textures(r, (u8)id);
    }
  }
}
