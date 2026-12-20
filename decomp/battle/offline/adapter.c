#include "ak.h"

void start_offline(void) { phase_prepare(); }
unsigned scene_time(int i) {
  SceneLayer *s = &active_battle.layers[i];
  if (!s->part)
    return -1;
  return s->part->cursor.time;
}
