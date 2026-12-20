#include "ak.h"

/* 003092E0 */
void place_idle(Battle *b) {
  Turn *t;
  Actors *side;
  int i;
  Actor *a;
  float sign;
  float y, z, scale;
  t = &turns[turn_index];
  side = SIDE(b, (u8)t->side);
  y = offheight;
  z = offdepth;
  scale = offscale;
  for (i = 0; i < 4; i++) {
    a = &side->actors[i];
    if (a->slot >= 0 && !has_anim(a)) {

      if (t->side)
        sign = -1.0f;
      else
        sign = 1.0f;
      copy_transform(&a->active, &overlay_default);
      a->active.local.translation.v[0] += a->distance;
      a->active.local.translation.v[1] += y;
      a->active.local.translation.v[2] += z;
      a->active.local.scale.v[0] *= scale;
      a->active.local.scale.v[1] *= scale;
      a->active.local.translation.v[0] *= sign;
      a->active.local.scale.v[0] *= sign;
      a->state = 7;
    }
  }
  b->script.current++;
}
