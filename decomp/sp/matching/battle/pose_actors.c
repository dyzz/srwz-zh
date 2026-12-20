#include "ak.h"

/* 00308D60 */
void pose_actors(Battle *b) {
  Actor *a;
  int i;
  u8 *args;
  Actors *side;
  Turn *t;
  args = params(b);
  t = &turns[turn_index];
  side = SIDE(b, (u8)t->side);
  for (i = 0; i < 4; i++) {
    a = &side->actors[(u8)i];
    if (a->anim) {
      set_actor_parts(a, args[0], args[1], args[2], args[3], 0);
      a->state = 5;
    } else {
      set_actor_parts(a, 1, 1, 1, 1, 0);
      a->state = 5;
    }
  }
  t = &turns[turn_index];
  side = SIDE(b, (u8)(t->side ^ 1));
  for (i = 0; i < 4; i++) {
    a = &side->actors[(u8)i];
    set_actor_parts(a, 1, 1, 1, 1, 0);
    a->state = 5;
  }
  b->script.current++;
}
