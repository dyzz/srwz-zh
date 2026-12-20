#include "ak.h"

/* 002FE020 */
void reset_store(Store *s) {
  s->table[0] = 0;
  s->table[1] = 0;
  s->table[2] = 0;
  s->table[3] = 0;
  s->table[4] = 0;
  s->table[5] = 0;
  s->table[6] = 0;
  s->table[7] = 0;
  s->table[8] = 0;
  s->table[9] = 0;
  s->table[10] = 0;
  s->table[11] = 0;
  s->table[12] = 0;
  s->table[13] = 0;
  s->table[15] = 0;
  s->table[16] = 0;
  s->table[14] = 0;
}

/* 002FE070 */
void clear_store(Store *s) {
  if (s->mem)
    free_bytes(s->mem);
  s->mem = 0;
  reset_store(s);
  s->bytes[2] = 0;
  s->bytes[3] = 0;
  s->bytes[4] = 0;
  s->bytes[5] = 0;
}

/* 002FE0D0 */
Store *destroy_store(Store *s, int deleting) {
  if (s) {
    clear_store(s);
    if ((s16)deleting > 0)
      __dl__FPv(s);
  }
  return s;
}
