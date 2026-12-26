#include "ak.h"

/* 00308FF0 */
void place_pair(Battle *b) {
  Turn *t;
  Shot *shot;
  u8 other;
  Target *first;
  Actor *front;
  Actor *back;
  Actors *side;
  const Standby *where;
  Target *second;
  u8 slot;
  float sign;
  t = &turns[turn_index];
  other = (u8)(t->side ^ 1);
  shot = &t->shots[0];
  first = &shot->hits.targets[0];
  second = &shot->hits.targets[1];
  sign = t->side ? 1.0f : -1.0f;
  slot = (u8)first->index;
  side = SIDE(b, (u8)other);
  front = &side->actors[slot];
  if (!has_anim(front)) {

    copy_transform(&front->active, &overlay_default);
    where = &positions[1];
    front->active.local.translation.v[0] += where->x;
    front->active.local.translation.v[1] += where->y;
    front->active.local.translation.v[2] += where->z - 5.0f;
    front->active.local.scale.v[0] = front->active.local.scale.v[0] * where->sx;
    front->active.local.scale.v[1] = front->active.local.scale.v[1] * where->sx;
    front->active.local.translation.v[0] *= sign;
    front->active.local.scale.v[0] *= sign;
    front->state = 7;
  }

  back = &SIDE(b, (u8)other)->actors[(u8)second->index];
  if (!has_anim(back)) {

    copy_transform(&back->active, &overlay_default);
    where = &positions[2];
    back->active.local.translation.v[0] += where->x;
    back->active.local.translation.v[1] += where->y;
    back->active.local.translation.v[2] += where->z;
    back->active.local.scale.v[0] = back->active.local.scale.v[0] * where->sx;
    back->active.local.scale.v[1] = back->active.local.scale.v[1] * where->sx;
    back->active.local.translation.v[0] *= sign;
    back->active.local.scale.v[0] *= sign;
    back->state = 7;
  }
  b->script.current++;
}
