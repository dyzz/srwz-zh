#include "ak.h"

/* 002F42F0 */
void init_nameplate(Icon *ic, int depth) {
  Sprite *p = &ic->image;
  p->z = (int)name_depth;
  p->w = 0;
  p->cy = 96;
  p->cx = -320;
  p->u = 168;
  p->v = 128;
  p->du = 120;
  p->dv = 128;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 0;
  p->m[3] = 13;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ic->depth = depth;
  ((IconBits *)&p->b)[3].bit5 = 1;
}
