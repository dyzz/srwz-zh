#include "ak.h"

/* 00308F10 */
void copy_actors(Battle *b) {
  int i, j;
  for (i = 0; i < 2; i++) {
    Actors *side = SIDE(b, i);
    for (j = 0; j < 4; j++) {
      /* This handler really makes a stack copy. Do not replace it with a
       * pointer. */
      Actor a = side->actors[j];
      set_actor_parts(&a, 1, 1, 1, 1, 0);
      a.state = 5;
    }
  }
  b->script.current++;
}
