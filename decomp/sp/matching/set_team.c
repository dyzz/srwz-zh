#include "menu.h"

/* 00412520 */
int set_team(void *cfg, s8 side, s16 id) {
  SideCopy *p = side ? (SideCopy *)cfg : (SideCopy *)cfg + 1;
  if (p->team == id)
    return 0;
  p->team = id;
  rebuild_teams(cfg);
  return 1;
}
