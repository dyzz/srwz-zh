#include "ak.h"

/* 0030B8B0 */
void wait_layers(Battle *b) {
  int i;
  Turn *t = &turns[turn_index];
  for (i = 0; i < t->count; i++) {
    SceneLayer *l = LAYER(b, i);
    if (l->script.op[l->script.current].code != 31)
      return;
    if (layer_busy(l))
      return;
  }
  if (playback.skip)
    release_cues();
  else if (cues_busy())
    return;
  b->script.current++;
}
