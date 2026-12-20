#include "ak.h"

/* 00309BD0 */
void reset_scenes(Battle *b) {
  init_scene(&b->layers[0], scene_a, 0);
  b->hud.upper.hidden = 1;
  b->hud.lower.hidden = 0;
  b->layers[0].hidden = 0;
  b->layers[1].hidden = 1;
  init_scene(&b->layers[1], scene_b, 4);
  b->script.current++;
}
