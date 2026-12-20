#include "menu.h"
extern void rebuild_teams(void *);

/* 00412150 */
void set_formation(void *cfg, s8 side, s8 type) {
  SideCopy *p;
  if (side)
    p = cfg;
  else
    p = (SideCopy *)cfg + 1;
  p->formation = type;
  rebuild_teams(cfg);
}
