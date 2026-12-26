#include "ak.h"

static inline void interpolate(Meter *m, float fraction) {
  m->now = m->from + fraction * (m->to - m->from);
}

static inline void update_panel(TargetPanel *p, float fraction) {
  int i;
  for (i = 0; i < p->count; i++) {
    Notice *n = p->items[i];
    interpolate(&n->hp, fraction);
    interpolate(&n->en, fraction);
  }
}

/* 002E63F0 */
void draw_target_c(TargetPanel *p, Transform *parent, u8 index) {
  float scale;
  int i;
  /* States 1 and 2 show the rotating plate before either meter. */
  switch (p->state) {
  case 0:
    return;
  case 3:
    scale = (float)(u32)p->time / (float)(u32)p->ticks[p->state];
    update_panel(p, 0);
    break;
  case 4:
    scale = 1;
    update_panel(p, 0);
    break;
  case 5:
    scale = 1;
    update_panel(p, (float)(u32)p->time / (float)(u32)p->ticks[p->state]);
    break;
  case 6:
    scale = 1;
    update_panel(p, 1);
    break;
  case 7:
    scale = 1;
    update_panel(p, 1);
    break;
  default:
    return;
  }
  for (i = 0; i < p->count; i++)
    draw_notice_meters(p->items[i], parent, index, scale);
}
