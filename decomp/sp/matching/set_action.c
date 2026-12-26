#include "menu.h"

/* 00411CD0 */
void set_action(void *cfg, s8 side, s8 index, ActionValue action) {
  SideCopy *p = side ? (SideCopy *)cfg : (SideCopy *)cfg + 1;
  p->action[(u8)index] = action.value;
  rebuild_teams(cfg);
}
