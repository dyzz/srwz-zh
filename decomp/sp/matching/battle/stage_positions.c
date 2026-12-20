#include "ak.h"

/* 0030B470 */
void stage_positions(Battle *b) {
  Turn *t;
  Actors *other;
  int i;
  Actor *a;
  u32 direction;
  Actors *side;
  float sign, y, z, scale, x;
  const Standby *where;
  t = &turns[turn_index];
  direction = t->side;
  sign = direction ? -1.0f : 1.0f;
  side = SIDE(b, direction);
  y = offheight;
  z = offdepth;
  scale = offscale;
  for (i = 0; i < 4; i++) {
    a = &side->actors[i];
    if (a->slot >= 0) {
      copy_transform(&a->staging, &overlay_default);
      if (a->slot > 0) {
        a->staging.local.translation.v[0] += a->distance;
        a->staging.local.translation.v[1] += y;
        a->staging.local.translation.v[2] += z;
        a->staging.local.scale.v[0] *= scale;
        a->staging.local.scale.v[1] *= scale;
      } else {
        where = &positions[1];
        a->staging.local.translation.v[0] += where->x;
        a->staging.local.translation.v[1] += where->y;
        a->staging.local.translation.v[2] += where->z;
        a->staging.local.scale.v[0] = a->staging.local.scale.v[0] * where->sx;
        a->staging.local.scale.v[1] = a->staging.local.scale.v[1] * where->sx;
      }
      a->staging.local.translation.v[0] *= sign;
      a->staging.local.scale.v[0] *= sign;
    }
  }
  other = SIDE(b, (u8)!direction);
  sign *= -1.0f;
  i = 0;
  x = offstage_x;
  for (; i < 4; i++) {
    a = &other->actors[i];
    copy_transform(&a->staging, &overlay_default);
    /* The second write replaces the signed per-unit distance. */
    a->staging.local.translation.v[0] = a->distance * sign;
    a->staging.local.translation.v[0] = x;
    a->staging.local.translation.v[1] = y;
    a->staging.local.translation.v[2] = z;
    a->staging.local.scale.v[0] = scale * sign;
    a->staging.local.scale.v[1] = scale;
  }
  {
    int first, second;
    first = !side->team->flags;
    second = !other->team->flags;
    scene_mode = ((u8)first << 1) + (u8)second;
  }
  for (i = 0; i < t->count; i++)
    queue_scene_reset(LAYER(b, i));
  b->script.current++;
}
