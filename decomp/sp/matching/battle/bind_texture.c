#include "ak.h"

/* 002F5360 */
void bind_texture(Renderer *r, int bank, int page, void *data) {
  Texture *t;
  u32 i;
  forget_pages(r, bank);
  t = &r->textures[bank].slot[page];
  t->header = (TextureHeader *)data;
  for (i = 0; i < t->header->count; i++) {
    TextureEntry *e = &t->pictures[i];
    e->info = texture_picture(t->header, i);
    e->pixels = texture_address(e->info, 0);
    if (!i) {
      u8 *p = texture_palette(e->info);
      int k;
      for (k = 0;
           k < (e->info->colors >> 8) + (int)((e->info->colors & 255) > 0);
           k++) {
        t->palettes[k] = p;
        p += 1024;
      }
    }
  }
  for (; i < 8; i++)
    t->pictures[i].pixels = 0;
}
