#include "ak.h"

/* 002E9DF0 */
void open_animation(Context *c, int first) {
  last_demo_sound = -1;
  bind_animation(&renderer, c, first);
  world_store = 0;
  get_store();
  release_cues();
  if (c->alternate) {
    if (c->show_alt)
      request_demo(&demo_files, &context->demos[0]);
    else
      request_demo(&demo_files, &context->demos[1]);
    demo_cursor = 0;
    phase = phase_wait;
  } else
    phase = phase_prepare;
}
