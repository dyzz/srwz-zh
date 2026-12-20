#include "ak.h"

/* 002EBB20 */
void draw_notice_effects(Notice *n, Transform *parent, u8 stagger, float amount,
                         u8 slot, u8 index) {
  int i;
  Transform *t = &n->transforms[2];
  copy_transform(&n->transforms[2], &panel_default);
  n->transforms[2].local.translation.v[0] = n->x;
  n->transforms[2].local.translation.v[1] = n->y + notice_offsets[index].y;
  combine_matrix(t, parent);
  for (i = 0; i < n->count; i++) {
    Icon *back = &n->middle[i];
    Icon *front = &n->top[i];
    if (stagger) {
      if (i > slot)
        front->image.color[3] = back->image.color[3] = 0;
      else if (i == slot)
        front->image.color[3] = back->image.color[3] = 128.0f * amount;
      else
        front->image.color[3] = back->image.color[3] = 128;
    } else
      front->image.color[3] = back->image.color[3] = 128.0f * amount;
    draw_node(&renderer, &n->transforms[2], back);
    draw_node(&renderer, &n->transforms[2], front);
  }
  if (n->active) {
    Icon *a = &n->extra[0], *b = &n->extra[1];
    if (stagger) {
      if (slot < 3u)
        return;
      if (slot == 3) {
        a->image.color[3] = 128.0f * amount;
        amount = 1.0f - amount;
        a->image.cx = -64.0f - number_shift * amount;
        draw_node(&renderer, &n->transforms[2], a);
        copy_icon(b, a);
        b->image.cx = -64.0f + number_shift * amount;
        draw_node(&renderer, &n->transforms[2], b);
      } else {
        a->image.color[3] = 128;
        a->image.cx = -64;
        draw_node(&renderer, &n->transforms[2], a);
      }
    } else {
      a->image.color[3] = 128.0f * amount;
      a->image.cx = -64;
      draw_node(&renderer, &n->transforms[2], a);
    }
  }
}

/* 004B39E0 */
const u32 number_shift = 8;
