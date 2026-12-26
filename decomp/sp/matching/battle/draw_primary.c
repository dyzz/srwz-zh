#include "ak.h"

/* 002ED830 */
void draw_primary(Primary *p, Transform *parent, u8 index) {
  int i;
  u8 slot, sub;
  float y;
  if (p->widget.state <= 1)
    return;
  y = notice_offsets[index].damage_y;
  /* Digits appear in three-step intervals and are submitted in reverse order
   * while fading. */
  slot = p->widget.time / 3;
  sub = p->widget.time % 3;
  switch (p->widget.state) {
  case 2:
    for (i = 0; i < p->count; i++) {
      Transform *t = &p->poses[i];
      Icon *digit = &p->digits[i];
      copy_transform(&p->poses[i], &panel_default);
      p->poses[i].local.translation.v[1] += y;
      if (i > slot) {
        float f = 0;
        t->local.scale.v[0] = f;
        t->local.scale.v[1] = f;
        t->local.scale.v[2] = 0;
        t->local.scale.v[3] = 0;
      } else if (i == slot) {
        float f = 0.5f * (1.0f + 1.5f * (3 - sub) / 3.0f);
        t->local.scale.v[0] = f;
        t->local.scale.v[1] = f;
        t->local.scale.v[2] = 0;
        t->local.scale.v[3] = 0;
      } else {
        float f = 0.5f;
        t->local.scale.v[0] = f;
        t->local.scale.v[1] = f;
        t->local.scale.v[2] = 0;
        t->local.scale.v[3] = 0;
      }
      combine_matrix(t, parent);
      digit->image.cx = (p->count * 48) / 2 - (i + 1) * 48;
      digit->image.cy = -20;
      draw_node(&renderer, t, digit);
    }
    break;
  case 3:
    for (i = p->count - 1; i >= 0; i--) {
      Transform *t = &p->poses[i];
      copy_transform(&p->poses[i], &panel_default);
      p->poses[i].local.translation.v[1] += y;

      combine_matrix(t, parent);
      {
        Icon *digit = &p->digits[i];
        digit->image.cx = (p->count * 48) / 2 - (i + 1) * 48;
        digit->image.cy = -20;
        draw_node(&renderer, t, digit);
      }
    }
    break;
  case 4:
    for (i = p->count - 1; i >= 0; i--) {
      Transform *t = &p->poses[i];
      copy_transform(&p->poses[i], &panel_default);
      p->poses[i].local.translation.v[1] += y;
      t->world.rgba.v[3] = 1.0f - (float)(u32)p->widget.time /
                                      (float)(u32)primary_ticks[p->kind][4];
      combine_matrix(t, parent);
      {
        Icon *digit = &p->digits[i];
        digit->image.cx = (p->count * 48) / 2 - (i + 1) * 48;
        digit->image.cy = -20;
        draw_node(&renderer, t, digit);
      }
    }
    break;
  }
}
