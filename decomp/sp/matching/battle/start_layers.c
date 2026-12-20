#include "ak.h"

/* 0030B800 */
void start_layers(Battle *b) {
  int i;
  Turn *turn = &turns[turn_index];
  int wait = 0;
  for (i = 0; i < turn->count; i++)
    wait = prime_scene(LAYER(b, i), turn, wait);
  if (!wait)
    b->script.current++;
}
