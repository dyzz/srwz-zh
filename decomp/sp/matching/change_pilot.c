#include "menu.h"
extern int slot_selectable(s8, s8), has_second_slot(s16);

/* 00411AE0 */
void set_pilot(void *cfg, s8 side, s8 pos, Unit key, s8 sub) {
  SideCopy *p = side_choices(cfg, side);
  u8 idx = (u8)pos;
  p->members[idx].pilots.units[sub].id.unit = key.id.unit;
  p->members[idx].pilots.units[sub].id.variant = key.id.variant;
  rebuild_teams(cfg);
  if ((u8)pos == 0 && !(u8)slot_selectable(side, 6)) {
    if (!(u8)has_second_slot(p->members[idx].key.id.unit))
      p->second_slot = -1;
    else
      p->second_slot =
          default_slot(p->members[idx].key, p->members[idx].pilots.units[0], 6);
    rebuild_teams(cfg);
  }
}
