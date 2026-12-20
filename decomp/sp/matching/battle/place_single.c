#include "ak.h"

/* 00308B50 */
void place_single(Battle *b) {
  Turn *t;
  u8 *p;
  u8 pos, id, other;
  Actor *a;
  Actors *side;
  float sign;
  const Standby *where;
  p = params(b);
  t = &turns[turn_index];
  id = p[4];
  other = (u8)(t->side ^ 1);
  pos = (u8)t->shots[0].hits.targets[id].index;
  side = SIDE(b, other);
  a = &side->actors[pos];
  sign = t->side ? 1.0f : -1.0f;
  copy_transform(&a->staging, &overlay_default);
  where = &positions[p[5]];
  if (!p[5])
    a->staging.local.translation.v[0] += a->distance;
  else
    a->staging.local.translation.v[0] += where->x;
  a->staging.local.translation.v[1] += where->y;
  a->staging.local.translation.v[2] += where->z;
  a->staging.local.scale.v[0] = a->staging.local.scale.v[0] * where->sx;
  a->staging.local.scale.v[1] = a->staging.local.scale.v[1] * where->sx;
  a->staging.local.translation.v[0] *= sign;
  a->staging.local.scale.v[0] *= sign;
  set_actor_parts(a, p[0], p[1], p[2], 0, 0);
  a->state = 5;
  b->script.current++;
}
