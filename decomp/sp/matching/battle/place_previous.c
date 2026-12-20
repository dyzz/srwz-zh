#include "ak.h"

/* 00309C40 */
void place_previous(Battle *b) {
  Turn *t;
  Actors *side;
  float sign;
  int pos;
  int i;
  Actor *a;
  const Standby *where;
  init_scene(&b->layers[0], scene_a, 0);
  b->hud.upper.hidden = 1;
  b->hud.lower.hidden = 0;
  b->layers[0].hidden = 0;
  b->layers[1].hidden = 1;
  init_scene(&b->layers[1], scene_b, 4);
  t = &turns[turn_index - 1];
  side = SIDE(b, t->side);
  sign = t->side ? -1.0f : 1.0f;
  pos = side->team->key * 3 + 3;
  i = 0;
  if (i < t->count) {
    Shot *shot = t->shots;
    do {
      a = &side->actors[shot->sources[0].index];
      a->tags[2] = 0;
      copy_transform(&a->active, &overlay_default);
      where = &positions[pos + 1 + i];
      a->active.local.translation.v[0] = where->x * sign;
      a->active.local.translation.v[1] += where->y;
      a->active.local.translation.v[2] += where->z;
      a->active.local.scale.v[0] = a->active.local.scale.v[0] * where->sx;
      a->active.local.scale.v[1] = a->active.local.scale.v[1] * where->sx;
      a->active.local.scale.v[0] *= sign;
      set_actor_parts(a, 0, 1, 0, 0, 0);
      a->state = 4;
      i++;
      shot++;
    } while (i < t->count);
  }
  b->script.current++;
}
