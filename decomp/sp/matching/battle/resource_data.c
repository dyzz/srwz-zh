#include "ak.h"

/* 002FE500 */
void parse_resource(Resource *r) {
  u8 *p = (u8 *)r->header;
  p += 4;
  r->groups = (Group *)p;
  p += (((u8 *)r->header)[1] + 1) * 4;
  r->items = (Item *)p;
  p += ((u8 *)r->header)[3] * 2;
  r->offsets = (u32 *)p;
  p += (((u8 *)r->header)[2] + 1) * 4;
  r->base = (u32 *)p;
}

/* 002FE560 */
void read_resource(Resource *r, void *data) {
  r->header = (int)data;
  parse_resource(r);
}

/* 002FE570 */
void parse_maps(Maps *m) {
  u8 *p = m->header + 4;
  int i;
  for (i = 0; i < m->header[1]; i++) {
    TileMap *t = &m->maps[i];
    u16 n;
    t->tiles = (TileData *)p;
    p += sizeof(TileData);
    t->entries = p;
    p += t->tiles->count * 8;
    t->map = p;
    n = t->tiles->w * t->tiles->h;
    n += n & 1;
    p += n * 2;
  }
}

/* 002FE600 */
void read_maps(Maps *m, void *data) {
  m->header = data;
  parse_maps(m);
}

/* 002FE610 */
void parse_bundle(Bundle *b, BundleData *data) {
  u8 *p = (u8 *)data;
  b->header = data;
  p += 8;
  b->a = p;
  p += b->header->a * 4;
  b->b = p;
  p += b->header->d * 8;
  b->c = p;
  p += b->header->b * 8;
  b->d = p;
  p += b->header->c * 4;
  b->e = p;
  p += b->header->e * 8;
  b->f = p;
}
