#include "ak.h"

/* 002EB0D0 */
void init_notice(Notice *n) {
  u32 i;
  Icon *ic = &n->base;
  Sprite *p = &ic->image;
  p->cy = 0;
  p->w = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 0;
  p->m[3] = 13;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  ic->depth = 16;
  p->b = 0;
  init_meter(&n->hp, 0);
  init_meter(&n->en, 1);
  init_notice_face(&n->face);
  n->active = 0;
  for (i = 0; i < 3; i++) {
    init_notice_base(&n->bottom[i], 160, 24);
    n->bottom[i].depth = 16;
    init_notice_center(&n->top[i], 32, 32);
    n->top[i].depth = 16;
    init_notice_center(&n->middle[i], 32, 32);
    n->middle[i].depth = 16;
  }
  init_notice_end(&n->extra[0], 128, 24);
  n->extra[0].depth = 16;
  init_notice_end(&n->extra[1], 128, 24);
  n->extra[1].depth = 16;
}
