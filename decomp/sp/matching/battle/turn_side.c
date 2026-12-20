#include "ak.h"

/* 00307EE0 */
Actors *turn_side(Battle *b, int other) {
  Turn *t = &turns[turn_index];
  return SIDE(b, t->side ^ other);
}
