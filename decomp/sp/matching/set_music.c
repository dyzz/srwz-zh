#include "menu.h"
extern int write_track(void *, s16);
extern void rebuild_teams(void *);

/* 004115E0 */
int set_track(void *cfg, s16 n) {
  if (write_track(cfg, n) == 1) {
    rebuild_teams(cfg);
    return 1;
  }
  return 0;
}
