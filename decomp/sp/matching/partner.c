#include "menu.h"
extern void choose_theme(void *, s8, int);
extern int pilot_capacity(Unit);
extern Unit auxiliary_key;
extern int find_pilot(Team *, s16);

/* 00411D10 */
int set_partner(void *cfg, s8 side, s8 pos, Unit key) {

  int changed = 0;
  SideCopy *p = side_choices(cfg, side);
  u8 idx = (u8)pos;
  u8 same = 0;
  if (p->members[idx].key.id.unit == key.id.unit &&
      p->members[idx].key.id.variant == key.id.variant)
    same = 1;
  if (same == 0) {
    set_unit(cfg, side, pos, key);
    changed = 1;
  } else
    choose_theme(cfg, side, 0);
  {
    Unit candidate = default_pilot(key);
    u8 same = 0;
    if (p->members[idx].pilots.units[0].id.unit == candidate.id.unit &&
        p->members[idx].pilots.units[0].id.variant == candidate.id.variant)
      same = 1;
    if (same == 0) {
      set_pilot(cfg, side, pos, candidate, 0);
      changed = 1;
    }
  }
  p->members[idx].pilots.units[1].id.unit = -1;
  p->members[idx].pilots.units[1].id.variant = -1;
  if ((u8)pilot_capacity(key) == 2) {
    s16 id = auxiliary_key.id.unit;
    rebuild_teams(cfg);
    if ((s16)find_pilot(&((Settings *)cfg)->team[0], id) == -1 &&
        (s16)find_pilot(&((Settings *)cfg)->team[1], id) == -1) {
      set_pilot(cfg, side, pos, auxiliary_key, 1);
      changed = 1;
    }
  }
  if ((u8)pos == 4)
    return changed;
  set_slot(cfg, side, pos,
           (s8)default_slot(p->members[idx].key,
                            p->members[idx].pilots.units[0], pos));
  if ((u8)pos == 0) {
    p->second_slot =
        default_slot(p->members[0].key, p->members[0].pilots.units[0], 6);
    rebuild_teams(cfg);
  }
  return 1;
}
