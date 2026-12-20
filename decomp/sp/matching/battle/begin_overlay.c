#include "ak.h"

/* 0030C450 */
void begin_overlay(Battle *b) {
  clear_draw_state(&renderer);
  b->effects.state = 3;
  playback.waiting = 1;
  b->script.current++;
}
