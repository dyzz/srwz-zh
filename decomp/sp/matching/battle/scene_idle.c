#include "ak.h"

/* 00304140 */
void wait_delay(SceneLayer *s) {
  if (s->delay > 0)
    count_scene(s);
  else if (s->delay >= 0) {
    s->delay = -1;
    s->script.current++;
  }
}

/* 003041A0 */
void scene_idle(SceneLayer *s) {}
