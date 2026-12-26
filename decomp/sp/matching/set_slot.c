#include "menu.h"

/* 00411C00 */
int set_slot(void *cfg, s8 side, s8 pos, s16 slot) {
  SideCopy *p = side_choices(cfg, side);
  int changed = 0;
  switch ((u8)pos) {
  case 0:
    if (p->slot != slot) {
      p->slot = slot;
      changed = 1;
    }
    break;
  case 3:
    if (p->support_slot != slot) {
      p->support_slot = slot;
      changed = 1;
    }
    break;
  case 6:
    if (p->second_slot != slot) {
      p->second_slot = slot;
      changed = 1;
    }
    break;
  }
  rebuild_teams(cfg);
  return changed;
}
