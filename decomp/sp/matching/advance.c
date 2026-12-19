#include "sp.h"

/* 002F3C90 */
int sequence_advance(Cursor *c, u8 dt) {
  c->time += dt;
  if (c->time < c->seq->duration)
    return 0;
  /* The first item supplies this check, even when item != 0. */
  if (!repeat_count(c->items)) {
    c->time = 0;
    return 0;
  }
  if (c->left > 0)
    c->left--;
  if (c->left) {
    c->time = 0;
    return 0;
  }
  if (c->item + 1 < c->group[1].offset - c->group[0].offset) {
    c->item++;
    return 1;
  }
  return 2;
}
