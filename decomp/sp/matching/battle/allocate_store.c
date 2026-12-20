#include "ak.h"

/* 002FDBB0 */
void allocate_store(Store *s) { s->mem = allocate_bytes(0x51c400); }

/* 002FDBE0 */
void init_sources(Store *s) {
  int i;
  u8 *p = s->mem;
  if (!p)
    return;
  s->table[13] = p;
  p += s->size * s->capacity;
  s->table[11] = p;
  s->table[12] = p + 0x18000;
  s->table[14] = p + 0x30000;
  s->table[15] = p + 0xca400;
  for (i = 0; i < 6; i++)
    s->table[i] = s->table[13] + s->size * i;
}
