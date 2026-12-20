#include "menu.h"
extern Unit cycle_unit(u8, s8, int), cycle_pilot(u8, s8, s8, int);
extern int cycle_team(s8, int), cycle_track(s16, int), cycle_formation(s8, int);
extern ActionValue cycle_action(s8, s8, int);

/* 00412990 */
int adjust_unit(void *cfg, s8 side, s8 pos, int delta) {
  Unit key = cycle_unit(side, pos, delta);
  return set_partner(cfg, side, pos, key);
}

/* 00412A00 */
int adjust_pilot(void *cfg, s8 side, s8 pos, s8 sub, int delta) {
  Unit before = viewer_pilot(cfg, side, pos, sub);
  Unit next = cycle_pilot(side, pos, sub, delta);
  u8 same = (before.id.unit == next.id.unit) &&
            (before.id.variant == next.id.variant);
  if (same == 1) {
    sound(6);
    return 0;
  }
  set_pilot(cfg, side, pos, next, sub);
  switch ((u8)pos) {
  case 1:
  case 2:
  case 4:
    return 1;
  case 0:
  case 3:
  case 6:
    break;
  }
  if (sub == 0) {
    set_slot(cfg, side, pos, (s16)cycle_slot(side, pos, 0));
    if ((u8)pos == 0)
      set_slot(cfg, side, 6, (s16)cycle_slot(side, 6, 0));
  }
  return 1;
}

/* 00412BC0 */
int adjust_slot(void *cfg, s8 side, s8 pos, int delta) {
  s16 slot = cycle_slot(side, pos, (s16)delta == 1 ? 1 : 2);
  return set_slot(cfg, side, pos, slot);
}

/* 00412C40 */
void adjust_mode(void *cfg, s8 side, s8 pos, int delta) {
  s8 modes[7] = {0, 3, 4, 5, 7, 7, 6};
  s8 mode = modes[(u8)pos];
  ActionValue value = cycle_action(side, mode, delta);
  set_action(cfg, side, mode, value);
}

/* 00412CE0 */
int adjust_team(void *cfg, s8 side, int delta) {
  return set_team(cfg, side, cycle_team(side, delta));
}

/* 00412D30 */
int adjust_track(void *cfg, int delta) {
  return set_track(cfg,
                   cycle_track(((Settings *)cfg)->choices.opts.music, delta));
}

/* 00412D70 */
void adjust_formation(void *cfg, s8 side, int delta) {
  set_formation(cfg, side, cycle_formation(side, delta));
}
