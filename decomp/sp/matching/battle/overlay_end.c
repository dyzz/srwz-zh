#include "ak.h"

/* 0030C4A0 */
void finish_overlay(Battle *b) {
  if (b->background.state == 4)
    return;
  clear_cache(&cache_a);
  clear_cache(&cache_b);
  playback.waiting = 0;
  b->script.current++;
}
