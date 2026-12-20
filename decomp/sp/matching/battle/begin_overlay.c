#include "ak.h"

/* 0030C450 */
void begin_overlay(Battle *b) {
  refresh_direction(&renderer);
  b->background.state = 3;
  playback.waiting = 1;
  b->script.current++;
}
