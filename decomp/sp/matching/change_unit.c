#include "menu.h"
extern int unit_kind(Unit), allows_team(Unit);

/* 00411860 */
int set_unit(void *cfg, s8 side, s8 pos, Unit key) {
  SideCopy *p = side_choices(cfg, side);
  u8 idx = (u8)pos;
  u8 a, b;
  u8 same = 0;
  if (p->members[idx].key.id.unit == key.id.unit &&
      p->members[idx].key.id.variant == key.id.variant)
    same = 1;
  if (same == 1) {
    choose_theme(cfg, side, 0);
    return 0;
  }
  a = unit_kind(p->members[idx].key);
  b = unit_kind(key);
  p->members[idx].key.id.unit = key.id.unit;
  p->members[idx].key.id.variant = key.id.variant;
  if (a != b ||
      ((u8)pilot_capacity(key) != 1 && (u8)pilot_capacity(key) != 2)) {
    p->members[idx].pilots.units[1].id.unit = -1;
    p->members[idx].pilots.units[1].id.variant = -1;
  }
  if ((u8)pos == 0 && key.id.unit != -1) {
    if (!(u8)allows_team(key)) {
      clear_choice(&p->members[1]);
      clear_choice(&p->members[2]);
      if (side_choices(cfg, side ^ 1)->formation == 2)
        side_choices(cfg, side ^ 1)->formation = 1;
    } else
      clear_choice(&p->members[4]);
    p->second_slot = default_slot(key, p->members[0].pilots.units[0], 6);
  }
  choose_theme(cfg, side, 0);
  rebuild_teams(cfg);
  return 1;
}
