#include "ak.h"

/* 002EAD00 */
void draw_meter(Meter *m, Transform *t) {
  u32 amount;
  const MeterStyle *d;
  int i;
  draw_node(&renderer, t, &m->label);
  d = &meter_styles[m->kind];
  amount = m->now;
  if (amount > d->limit) {
    for (i = 0; i < d->digits; i++)
      draw_meter_overflow(m, t, i);
  } else {
    for (i = 0; i < d->digits; i++) {
      draw_meter_digit(m, t, i, amount % 10);
      amount /= 10;
      if (!amount)
        break;
    }
  }
  draw_node(&renderer, t, &m->empty);
  m->filled.image.u = d->width * m->now / m->maximum;
  draw_node(&renderer, t, &m->filled);
}

#ifndef SRWZ_MAINLINE
/* 002EAE80 */
void tick_meter(Meter *m, float fraction) {
  float ratio;
  int color;
  const MeterColor *p;
  m->now = m->from + fraction * (m->to - m->from);
  /* The displayed color follows the truncated interpolated value. */
  ratio = (float)m->now / m->maximum;
  if (ratio > 0.25f)
    color = 0;
  else if (ratio > 0.1f)
    color = 1;
  else
    color = 2;
  p = &meter_colors[color];
  m->color[0] = p->rgba[0];
  m->color[1] = p->rgba[1];
  m->color[2] = p->rgba[2];
  m->color[3] = p->rgba[3];
}

/* 004B3AB0 */
const MeterColor meter_colors[3] = {
    {{128, 128, 128, 128}}, {{128, 128, 0, 128}}, {{128, 0, 0, 128}}};
#endif
