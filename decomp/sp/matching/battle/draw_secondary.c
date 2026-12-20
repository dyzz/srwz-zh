#include "ak.h"

/* 002EDEF0 */
void draw_secondary(Secondary *p, Transform *parent, u8 index) {
  u8 slot;
  u32 sub;
  int i;
  if (!p->widget.state)
    return;
  copy_transform(&p->pose, &panel_default);
  p->pose.local.translation.v[0] = -96;
  p->pose.local.translation.v[1] = 12.0f + notice_offsets[index].y;
  combine_matrix(&p->pose, parent);
  slot = p->widget.time / 5;
  sub = (u8)(p->widget.time % 5);
  for (i = 0; i < p->item->count; i++) {
    Icon *bottom = &p->item->bottom[i], *middle = &p->item->middle[i],
         *top = &p->item->top[i];
    switch (p->widget.state) {
    case 1:
      if (i > slot)
        bottom->image.color[3] = middle->image.color[3] = top->image.color[3] =
            0;
      else if (i == slot)
        bottom->image.color[3] = middle->image.color[3] = top->image.color[3] =
            (float)sub * 128.0f / 5.0f;
      else
        bottom->image.color[3] = middle->image.color[3] = top->image.color[3] =
            128;
      break;
    case 2:
      bottom->image.color[3] = middle->image.color[3] = top->image.color[3] =
          128;
      break;
    case 3:
      bottom->image.color[3] = middle->image.color[3] = top->image.color[3] =
          128.0f * (1.0f - (float)(u32)p->widget.time /
                               (float)(u32)p->widget.ticks[p->widget.state]);
      break;
    }
    draw_node(&renderer, &p->pose, bottom);
    draw_node(&renderer, &p->pose, middle);
    draw_node(&renderer, &p->pose, top);
  }
  if (p->item->active) {
    Icon *a = &p->item->extra[0];
    switch (p->widget.state) {
    case 1:
      if (i > slot)
        a->image.color[3] = 0;
      else if (i == slot) {
        Icon *b = &p->item->extra[1];
        float f;
        a->image.color[3] = 128 * (u8)sub / 5;
        f = 1.0f - (float)(u32)sub / 5.0f;
        a->image.cx = -a->image.u / 2 - secondary_shift * f;
        /* The original passes the second icon to both sides of this copy. */
        copy_icon(b, b);
        b->image.cx = -a->image.u / 2 + secondary_shift * f;
        draw_node(&renderer, &p->pose, b);
      } else {
        a->image.color[3] = 128;
        a->image.cx = -a->image.u / 2;
      }
      break;
    case 2:
      a->image.color[3] = 128;
      a->image.cx = -a->image.u / 2;
      break;
    case 3:
      a->image.color[3] =
          128.0f * (1.0f - (float)(u32)p->widget.time /
                               (float)(u32)p->widget.ticks[p->widget.state]);
      a->image.cx = -a->image.u / 2;
      break;
    }
    draw_node(&renderer, &p->pose, a);
  }
}

/* 004B3CB8 */
const u32 secondary_shift = 8;
