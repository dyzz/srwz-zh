#include "sp.h"

/* 002F3D60 */
int rewind_seq(Cursor *c) {
  switch (c->group->mode) {
  case 0:
    c->time = 0;
    return 0;
  case 1:
    c->time--;
    return 2;
  case 2:
    c->time = 0;
    if (c->group[1].offset - c->group[0].offset == 1)
      return 0;
    return 2;
  default:
    c->time = 0;
    return 0;
  }
}
