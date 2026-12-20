#include "ak.h"

/* 002ED460 */
void select_direction(Renderer *r, int n) {
  r->reverse = n;
  r->direction = r->reverse ^ r->timeline.turns[r->timeline.index].side;
}

/* 002ED4B0 */
void refresh_direction(Renderer *r) {
  r->direction = r->reverse ^ r->timeline.turns[r->timeline.index].side;
}

/* 002ED500 */
Shadow *free_shadow(Renderer *r) {
  int i;
  for (i = 0; i < 9; i++) {
    Shadow *s = &r->shadows[i];
    if (!s->live)
      return s;
  }
  script_error(full_shadows, 9, battle_source, AK_VERSION(293, 257));
  return 0;
}
