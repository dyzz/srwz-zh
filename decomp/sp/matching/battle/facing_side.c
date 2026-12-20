#include "ak.h"

/* 00307E90 */
Actors *facing_side(Battle *b, int other) {
  Turn *t = &turns[turn_index];
  return SIDE(b, reverse_side ^ (t->side ^ other));
}
