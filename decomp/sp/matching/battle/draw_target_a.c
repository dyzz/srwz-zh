#include "ak.h"

/* 002EC7A0 */
void draw_target_a(TargetPanel *p, Transform *parent, u8 index) {
  float angle, scale;
  int i;
  switch (p->state) {
  case 0:
    return;
  case 1:
    scale = (float)(u32)p->time / (float)(u32)p->ticks[p->state];
    angle = 1.0f - scale;
    break;
  case 7:
    angle = (float)(u32)p->time / (float)(u32)p->ticks[p->state];
    scale = 1.0f - angle;
    break;
  default:
    scale = 1;
    angle = 0;
  }
  for (i = p->count - 1; i >= 0; i--) {
    Notice *n = p->items[i];
    draw_notice_base(n, parent, index, angle);
    draw_notice_face(n, parent, index);
  }
  draw_target_marker(p, parent, index, scale);
}
