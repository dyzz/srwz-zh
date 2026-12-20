#include "ak.h"

/* 00307140 */
void init_hud_strip(Icon *ic, s16 y, s16 height) {
  Sprite *p = &ic->image;
  p->color[0] = 0;
  p->color[1] = 0;
  p->color[2] = 0;
  p->color[3] = 16;
  p->z = 22;
  p->w = 0;
  p->cx = -320;
  p->cy = y;
  p->u = 640;
  p->v = height;
  p->du = 0;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 0;
  p->m[3] = 0;
  p->m[4] = 0;
  p->m[5] = 128;
  p->m[6] = 0;
  p->m[7] = 128;
  p->a = 0;
  p->b = 0;
  ((IconBits *)&p->b)[1].bit6 = 1;
  ((IconBits *)&p->b)[3].bit6 = 1;
  ((IconBits *)&p->b)[3].bit5 = 1;
}

#ifdef SRWZ_MAINLINE
/* 002EE000 */
void init_hud_bg(Icon *ic, s16 y, s16 height) {
  Sprite *p = &ic->image;
  p->color[0] = 0;
  p->color[1] = 0;
  p->color[2] = 0;
  p->color[3] = 128;
  p->w = 0;
  p->cx = -320;
  p->cy = y;
  p->v = height;
  p->u = 640;
  p->du = 0;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((IconBits *)&p->b)[1].bit6 = 1;
  ((IconBits *)&p->b)[3].bit6 = 1;
}

/* 002EE090 */
void init_hud_shade(Icon *ic, s16 y, s16 height, int upper) {
  Sprite *p = &ic->image;
  p->color[3] = 128;
  p->w = 0;
  p->cy = y;
  if (upper) {
    p->cx = 320;
    p->u = -320;
  } else {
    p->cx = -320;
    p->u = 320;
  }
  p->v = height;
  p->du = 0;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 80;
  p->m[3] = 13;
  p->m[4] = 15;
  p->m[5] = 0;
  p->m[6] = 15;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((SpriteAttr *)p)->attr.pair = 1;
  ((SpriteAttr *)p)->attr.bit2 = 1;
  ((IconBits *)&p->b)[1].bit3 = 1;
  ((IconBits *)&p->b)[3].bit6 = 1;
}

/* 002EE170 */
void init_hud_edge(Icon *ic, s16 y, s16 height, int upper) {
  Sprite *p = &ic->image;
  p->color[0] = 0;
  p->color[1] = 0;
  p->color[2] = 0;
  p->color[3] = 0;
  p->w = 0;
  p->cy = y;
  if (upper) {
    p->cx = 320;
    p->u = -320;
  } else {
    p->cx = -320;
    p->u = 320;
  }
  p->v = height;
  p->du = 0;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 0;
  p->m[3] = 0;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 128;
  p->a = 0;
  p->b = 0;
  ((SpriteAttr *)p)->attr.bit6 = 1;
  ((SpriteAttr *)p)->attr.pair = 2;
  ((SpriteAttr *)p)->attr.bit2 = 1;
  ((IconBits *)&p->b)[1].bit3 = 1;
  ((IconBits *)&p->b)[3].bit6 = 1;
}
#else
/* 00307200 */
void init_hud_pattern(Icon *ic, s16 y, s16 height, int upper) {
  Sprite *p = &ic->image;
  p->color[3] = 128;
  p->w = 0;
  p->cy = y;
  p->u = 640;
  p->cx = -320;
  p->v = height;
  p->du = 0;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 80;
  p->m[3] = 13;
  p->m[4] = 63;
  p->m[5] = 0;
  p->m[6] = 63;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((IconBits *)&p->b)[1].pair = 1;
  ((IconBits *)&p->b)[1].bit2 = 1;
  ((IconBits *)&p->b)[1].bit3 = 1;
  ((IconBits *)&p->b)[3].bit6 = 1;
  ic->bank = 16;
}

/* 003072D0 */
void init_hud_bg(Icon *ic, s16 y, s16 height) {
  Sprite *p = &ic->image;
  p->color[0] = 0;
  p->color[1] = 0;
  p->color[2] = 0;
  p->color[3] = 128;
  p->w = 0;
  p->cx = -320;
  p->u = 640;
  p->cy = y;
  p->v = height;
  p->du = 0;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((IconBits *)&p->b)[1].bit6 = 1;
  ((IconBits *)&p->b)[3].bit6 = 1;
}

/* 00307360 */
void init_hud_shade(Icon *ic, s16 y, s16 height, int upper) {
  Sprite *p = &ic->image;
  p->color[0] = 0;
  p->color[1] = 0;
  p->color[2] = 0;
  p->color[3] = 128;
  p->w = 0;
  p->cx = -320;
  p->u = 640;
  p->cy = y;
  p->v = height;
  p->du = 0;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 64;
  p->a = 0;
  p->b = 0;
  ((SpriteAttr *)p)->attr.bit6 = 1;
  ((SpriteAttr *)p)->attr.pair = 2;
  ((SpriteAttr *)p)->attr.bit2 = 0;
  if (upper)
    ((IconBits *)&ic->image.b)[1].bit3 = 0;
  else
    ((IconBits *)&ic->image.b)[1].bit3 = 1;
  ((IconBits *)&p->b)[3].bit6 = 1;
}

/* 00307470 */
void init_hud_edge(Icon *ic, s16 y, s16 height, int upper) {
  Sprite *p = &ic->image;
  p->color[0] = 0;
  p->color[1] = 0;
  p->color[2] = 0;
  p->color[3] = 128;
  p->w = 0;
  p->cx = -320;
  p->u = 640;
  p->cy = y;
  p->v = height;
  p->du = 0;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 0;
  p->m[3] = 0;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((SpriteAttr *)p)->attr.bit6 = 1;
  ((SpriteAttr *)p)->attr.pair = 2;
  ((SpriteAttr *)p)->attr.bit2 = 0;
  if (upper)
    ((IconBits *)&ic->image.b)[1].bit3 = 1;
  else
    ((IconBits *)&ic->image.b)[1].bit3 = 0;
  ((IconBits *)&p->b)[3].bit6 = 1;
}
#endif

/* 00307580 */
void init_hud_trim(Icon *ic, s16 y, int upper) {
  Sprite *p = &ic->image;
  p->color[0] = 0;
  p->color[1] = 0;
  p->color[2] = 0;
  p->color[3] = 128;
  p->w = 0;
  p->cx = -320;
  if (upper) {
    p->cy = y + 8;
    p->v = -8;
  } else {
    p->cy = y - 8;
    p->v = 8;
  }
  p->u = 640;
  p->du = 0;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 0;
  p->m[3] = 0;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((IconBits *)&p->b)[1].bit6 = 1;
  ((IconBits *)&p->b)[1].pair = 2;
  ((IconBits *)&p->b)[1].bit2 = 0;
  ((IconBits *)&p->b)[1].bit3 = 0;
  ((IconBits *)&p->b)[3].bit6 = 1;
}
