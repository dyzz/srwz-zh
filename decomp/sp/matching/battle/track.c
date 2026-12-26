#include "ak.h"

/* 002FDB50 */
void init_track(Track *t, Bin *pool) {
  init_bin(&t->entries, pool);
  t->tags[1] = 0;
  t->tags[4] = 0;
  t->tags[2] = 0;
  t->tags[3] = 0;
  t->tags[0] = 0;
  t->tags[6] = 0;
  t->state = 0;
  t->type = 0;
  t->live = 0;
}

/* 002FDBA0 */
void clear_track(Track *t) { clear_bin(&t->entries); }
