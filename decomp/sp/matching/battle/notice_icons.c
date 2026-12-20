#include "ak.h"

/* 002F4390 */
void init_notice_base(Icon *ic, int width, int height) {
  Sprite *p = &ic->image;
  p->w = 0;
  p->cx = -100;
  p->u = width;
  p->v = height;
  p->du = 0;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 65;
  p->m[3] = 9;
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
}

/* 002F4410 */
void init_notice_center(Icon *ic, int width, int height) {
  Sprite *p = &ic->image;
  p->w = 0;
  p->cx = 68;
  p->u = width;
  p->v = height;
#ifdef SRWZ_MAINLINE
  p->du = 88;
  p->dv = 112;
#else
  p->du = 64;
  p->dv = 32;
#endif
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 64;
  p->m[3] = 13;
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
}

/* 002F4490 */
void init_notice_end(Icon *ic, int width, int height) {
  Sprite *p = &ic->image;
  p->w = 0;
  p->u = width;
  p->v = height;
  p->du = 384;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 89;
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
}

/* 002F4510 */
void init_surface(void *surface) {
  Sprite *p = (Sprite *)surface;
  p->z = 511;
  p->w = 0;
  p->cx = -160;
  p->cy = -112;
  p->u = 320;
  p->v = 224;
  p->du = 0;
  p->dv = 0;
  p->color[0] = 0;
  p->color[1] = 0;
  p->color[2] = 0;
  p->color[3] = 128;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((IconBits *)&p->b)[1].bit6 = 1;
  ((IconBits *)&p->b)[3].bit5 = 1;
  ((IconBits *)&p->b)[3].bit6 = 1;
}

/* 002F45C0 */
void init_strip(Strip *surface) {
  Sprite *p = (Sprite *)surface;
  p->z = 511;
  p->w = 0;
  p->cx = 160;
  p->cy = -112;
  p->u = 80;
  p->v = 224;
  p->du = 0;
  p->dv = 0;
  p->color[0] = 0;
  p->color[1] = 0;
  p->color[2] = 0;
  p->color[3] = 128;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((IconBits *)&p->b)[1].bit6 = 1;
  ((IconBits *)&p->b)[1].pair = 2;
  ((IconBits *)&p->b)[1].bit2 = 1;
  ((IconBits *)&p->b)[1].bit3 = 1;
  ((IconBits *)&p->b)[3].bit5 = 1;
  ((IconBits *)&p->b)[3].bit6 = 1;
}
