#include "ak.h"

/* 002EA930 */
void init_meter(Meter *m, int kind) {
  const MeterStyle *d;
  Icon *ic, *to;
  Sprite *p;
  m->kind = kind;
  d = &meter_styles[m->kind];
  ic = &m->label;
  p = &ic->image;
  p->cx = -76;
  p->cy = d->label_y;
  p->w = 0;
  p->u = 40;
  p->v = 16;
  p->du = d->label_u;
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
  ic->depth = 16;
  p->b = 0;
  ic = &m->empty;
  p = &ic->image;
  p->cx = d->x;
  p->cy = d->y;
  p->w = 0;
  p->u = d->width;
  p->v = 8;
  p->du = d->u;
  p->dv = 0;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 120;
  p->m[3] = 1;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  ic->depth = 16;
  p->b = 0;
  to = &m->filled;
  copy_icon(to, ic);
  to->image.dv = 8;
}

/* 002EAAF0 */
Icon *copy_sprite_base(Icon *dst, Icon *src) {
  Sprite *p = &dst->image, *q = &src->image;
  p->x = q->x;
  p->y = q->y;
  p->z = q->z;
  p->w = q->w;
  p->sx = q->sx;
  p->sy = q->sy;
  p->rot = q->rot;
  p->color[0] = q->color[0];
  p->color[1] = q->color[1];
  p->color[2] = q->color[2];
  p->color[3] = q->color[3];
  p->a = q->a;
  /* The base copier transfers this union word through an FPR. */
  *(float *)&p->b = *(float *)&q->b;
  return dst;
}

/* 004B39F0 */
const MeterStyle meter_styles[2] = {{192, -22, 48, 6, 99999, 272, 104, -30, -4},
                                    {232, 6, 0, 3, 999, 376, 56, 20, 10}};
