#include "ak.h"

/* 003086A0 */
void arrange_formation(Battle *b) {
  int i;
  Actor *reserve;
  Actor *opponent;
  Actor *solo;
  Actors *other;
  Turn *t;
  int pos;
  Actor *a;
  Actors *side;
  float sign;
  const Standby *where;
  t = &renderer.timeline.turns[0];
  side = SIDE(b, t->side);
  sign = t->side ? -1.0f : 1.0f;
  if (side->team->count > 1U) {
    pos = side->team->key * 3 + 3;
    for (i = 0; i < 4; i++) {

      a = &side->actors[i];
      copy_transform(&a->active, &overlay_default);
      where = &positions[i + pos];
      a->active.local.translation.v[0] = where->x * sign;
      a->active.local.translation.v[1] += where->y;
      a->active.local.translation.v[2] += where->z;
      a->active.local.scale.v[0] = a->active.local.scale.v[0] * where->sx;
      a->active.local.scale.v[1] = a->active.local.scale.v[1] * where->sx;
      a->active.local.scale.v[0] *= sign;
      set_actor_parts(a, 1, 1, 1, 0, 0);
      a->state = 4;
    }
  } else {
    {

      solo = &side->actors[0];
      copy_transform(&solo->active, &overlay_default);
      where = &positions[1];
      solo->active.local.translation.v[0] = where->x * sign;
      solo->active.local.translation.v[1] += where->y;
      solo->active.local.translation.v[2] += where->z;
      solo->active.local.scale.v[0] = solo->active.local.scale.v[0] * where->sx;
      solo->active.local.scale.v[1] = solo->active.local.scale.v[1] * where->sx;
      solo->active.local.scale.v[0] *= sign;
      set_actor_parts(solo, 1, 1, 1, 0, 0);
      solo->state = 4;
    }
    for (i = 1; i < 4; i++) {
      reserve = &side->actors[i];
      copy_transform(&reserve->active, &overlay_default);
      reserve->active.local.translation.v[0] = reserve->distance * sign;
      reserve->active.local.translation.v[1] += offheight;
      reserve->active.local.translation.v[2] += offdepth;
      {
        float scale = offscale;
        reserve->active.local.scale.v[0] *= scale;
        reserve->active.local.scale.v[1] *= scale;
      }
      reserve->active.local.scale.v[0] *= sign;
      set_actor_parts(reserve, 1, 1, 1, 0, 0);
      reserve->state = 4;
    }
  }
  other = SIDE(b, (u8)!t->side);
  for (i = 0; i < 4; i++) {
    opponent = &other->actors[i];
    set_actor_parts(opponent, 1, 1, 1, 0, 0);
    opponent->state = 4;
  }
  b->script.current++;
}
