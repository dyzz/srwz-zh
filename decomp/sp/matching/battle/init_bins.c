#include "ak.h"

/* 002F52B0 */
void init_bins(Renderer *r, Bin *pool, int address) {
  BinCursor i;
  materialize_pool(pool, (u8 *)r + 0xccd0, 1280, 8, (u8 *)r + 0xa4d0);
  for (i = 0; i < 1024; i++)
    init_bin(&r->bins[i], pool);
  address = init_pages(&r->images, address, 128);
  init_pages(&r->palettes, address, 2);
}
