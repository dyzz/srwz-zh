#include "ak.h"

/* 002F46C0 */
void init_gate_icon(Icon *ic, int depth) {
  Sprite *p = &ic->image;
  p->w = 0;
  p->u = 152;
  p->v = 40;
  p->du = 0;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 73;
  p->m[3] = 5;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((IconBits *)&p->b)[3].bit6 = 1;
  p->color[0] = 128;
  p->color[1] = 128;
  p->color[2] = 128;
  p->color[3] = 128;
  ic->depth = depth;
}
