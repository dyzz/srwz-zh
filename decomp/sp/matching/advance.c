#include "sp.h"

/* 002F3C90 */
int sequence_advance(Cursor *c, u8 dt) {
  int count;
  c->time += dt;
  if (c->time < c->seq->duration)
    return 0;
  if (c->items->repeat)
    count = c->items->repeat;
  else
    count = 1;
  if (!count) {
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
