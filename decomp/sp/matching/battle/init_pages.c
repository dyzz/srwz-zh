#include "ak.h"

/* 002FE470 */
int init_pages(PageTable *t, int base, int width) {
  int i;
  t->current = 0;
  t->next = 0;
  for (i = 0; i < 32; i++) {
    t->slot[i].valid = 0;
    t->slot[i].address = base;
    base += width;
  }
  return base;
}
