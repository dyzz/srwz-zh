#include "ak.h"

/* 00303340 */
void init_scene(SceneLayer *s, void *info, int index) {
  s->info = info;
  s->info->reset = index;
  init_cue_window(&s->window, 160, scene_windows[index].anchor, 480, 80, 0, 1);
}
