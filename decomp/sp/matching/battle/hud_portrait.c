#include "ak.h"

/* 00306F40 */
void init_portrait_back(Icon *ic, s16 x, s16 y) {
  Sprite *p = &ic->image;
  p->z = (int)hud_depth;
  p->w = 0;
  p->cx = x;
  p->cy = y * 2;
  p->u = 96;
  p->v = 96;
  p->du = 384;
  p->dv = 0;
  ic->right = 512;
  ic->bottom = 128;
  p->m[0] = 66;
  p->m[1] = 0;
  p->m[2] = 17;
  p->m[3] = 13;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((IconFirst *)&p->b)[2].bit0 = 1;
  ((IconBits *)&p->b)[1].bit5 = 1;
  ((IconBits *)&p->b)[3].bit5 = 1;
  ((IconBits *)&p->b)[3].bit4 = 1;
  ic->depth = 16;
}

/* 00307050 */
void init_portrait_front(Icon *ic, s16 x, s16 y) {
  Sprite *p = &ic->image;
  p->z = (int)hud_depth;
  p->w = 0;
  p->cx = x;
  p->cy = y * 2;
  p->u = 96;
  p->v = 96;
  p->du = 384;
  p->dv = 128;
  ic->right = 512;
  ic->bottom = 256;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 49;
  p->m[3] = 13;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((IconBits *)&p->b)[3].bit5 = 1;
  ((IconBits *)&p->b)[3].bit4 = 1;
  ic->depth = 16;
}
