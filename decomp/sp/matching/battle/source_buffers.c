#include "ak.h"

/* 002FDCB0 */
void init_cutins(Store *s) {
  if (s->mem) {
    if (!s->table[15])
      init_sources(s);
    {
      int width = s->width;
      int slots = s->slots;
      u8 *ptr = s->table[15];
      ptr += width * slots;
      s->table[16] = ptr;
    }
  }
}

/* 002FDD10 */
void *get_store_slot(Store *s, int n) {
  if (n < 6)
    return s->table[n];
  return s->table[0];
}

/* 002FDD40 */
void *page_buffer(Store *s) {
  if (s->bytes[5] < s->pages)
    return s->table[11 + s->bytes[5]++];
  return 0;
}

/* 002FDD70 */
void *source_buffer(Store *s) {
  if (s->table[15] && s->bytes[3] < s->slots) {
    s->table[6 + s->bytes[3]] = s->table[15] + s->width * s->bytes[3];
    return s->table[6 + s->bytes[3]++];
  }
  return 0;
}
