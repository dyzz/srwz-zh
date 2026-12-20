#include "ak.h"

/* 002EAB60 */
void draw_meter_digit(Meter *m, Transform *t, int index, int digit) {
  const MeterStyle *d = &meter_styles[m->kind];
  Icon *ic = &m->digits[index];
  Sprite *p = &ic->image;
  p->u = 16;
  p->v = 16;
  p->cx = d->right - p->u * index;
  p->cy = d->label_y;
  p->w = 0;
  p->du = p->u * digit;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 48;
  p->m[3] = 1;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  ic->bank = 16;
  p->b = 0;
#ifndef SRWZ_MAINLINE
  ((IconBits *)&p->b)[3].bit6 = 1;
  p->color[0] = m->color[0];
  p->color[1] = m->color[1];
  p->color[2] = m->color[2];
  p->color[3] = m->color[3];
#endif
  draw_node(&renderer, t, ic);
}

/* 002EAC50 */
void draw_meter_overflow(Meter *m, Transform *t, int index) {
  const MeterStyle *d = &meter_styles[m->kind];
  Icon *ic = &m->digits[index];
  Sprite *p = &ic->image;
  p->u = 16;
  p->v = 16;
  p->cx = d->right - p->u * index;
  p->cy = d->label_y;
  p->w = 0;
  p->du = 160;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 48;
  p->m[3] = 1;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  ic->bank = 16;
  p->b = 0;

  draw_node(&renderer, t, ic);
}
