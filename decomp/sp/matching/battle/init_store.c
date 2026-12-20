#include "ak.h"

/* 002FE130 */
Store *init_store(Store *s) {
  s->mem = 0;
  reset_store(s);
  s->bytes[0] = 0;
  s->bytes[1] = 0;
  s->bytes[2] = 0;
  s->bytes[3] = 0;
  s->bytes[4] = 0;
  s->bytes[5] = 0;
  s->size = 0x51000;
  s->capacity = 6;
  s->pages = 2;
  s->width = 0;
  s->slots = 0;
  s->stride = 0;
  s->limit = 0;
  return s;
}
