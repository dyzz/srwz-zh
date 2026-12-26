#include "ak.h"

/* 002ED410 */
Part *free_part(Renderer *r) {
  int i;
  for (i = 0; i < 32; i++) {
    Part *p = &r->parts[i];
    if (!attached(p->cursor.res))
      return p;
  }
  return 0;
}
