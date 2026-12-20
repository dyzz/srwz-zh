#include "ak.h"
static inline void clear_cache(Cache *c) {
  int i;
  for (i = 0; i < 64u; i++) {
    c->entries[i].b = 0;
    c->entries[i].a = 0;
  }
  c->count = 0;
  c->cursor = 0;
}

/* 0030C4A0 */
void finish_overlay(Battle *b) {
  if (b->background.state == 4)
    return;
  clear_cache(&cache_a);
  clear_cache(&cache_b);
  playback.waiting = 0;
  b->script.current++;
}
