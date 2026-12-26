#include "ak.h"

/* 002EF7A0 */
int is_pair(Turn *t) {
  Actors *group = &actor_groups[t->side];
  return group->team->key == 2;
}
