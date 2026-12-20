#include "ak.h"

/* 002FDDE0 */
void *cutin_buffer(Store *s) {
  if (s->table[16] && s->bytes[4] < s->limit) {
    s->table[9 + s->bytes[4]] = s->table[16] + s->stride * s->bytes[4];
    return (void *)s->table[9 + s->bytes[4]++];
  }
  return 0;
}

/* 002FDE50 */
void reset_sources(Store *s) {
  s->table[6] = 0;
  s->table[7] = 0;
  s->table[8] = 0;
  s->bytes[3] = 0;
}

/* 002FDE70 */
void reset_cutins(Store *s) {
  s->table[9] = 0;
  s->table[10] = 0;
  s->bytes[4] = 0;
}

/* 002FDE80 */
void reset_bank_index(Store *s) { s->bytes[5] = 0; }
