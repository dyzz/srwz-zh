#include "ak.h"

/* 003094B0 */
void retire_side(Battle *b) {
  Turn *t = &turns[turn_index];
  Actors *a = SIDE(b, (u8)t->side);
  int i;
  for (i = 0; i < 4; i++) {
    Actor *m = &a->actors[i];
    if (has_anim(m))
      m->state = 6;
  }
  b->script.current++;
}

/* 00309520 */
void retire_actors(Battle *b) {
  Turn *t = &turns[turn_index];
  u8 side = (u8)t->side;
  Actors *a = SIDE(b, side);
  u8 other;
  int i;
  for (i = 0; i < 4; i++) {
    Actor *m = &a->actors[i];
    if (m->slot < 0 && has_anim(m))
      m->state = 6;
  }
  other = !side;
  i = 0;
  a = SIDE(b, (u8)other);
  for (; i < 4; i++) {
    Actor *m = &a->actors[(u8)i];
    if (has_anim(m))
      m->state = 6;
  }
  b->script.current++;
}
