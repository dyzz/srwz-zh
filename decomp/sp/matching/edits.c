#include "menu.h"
extern int slot_selectable(s8, s8);

/* 00431640 */
void choose_unit(Unit key) { set_unit(config, SIDE, POS, key); }

/* 00431680 */
void choose_pilot(Unit key, s8 sub) { set_pilot(config, SIDE, POS, key, sub); }

/* 004316C0 */
void choose_slot(s16 slot) { set_slot(config, SIDE, POS, slot); }
/* The selector passes a zero-extended byte, while the inner accessors
 * forward a signed char. The promoted int declaration matches this C90
 * parameter form. Valid positions are 0..6. */

/* 004316E0 */
void swap_units(from) s8 from;
{
  Unit a = viewer_unit(config, SIDE, from);
  Unit b = viewer_pilot(config, SIDE, from, 0);
  Unit c = viewer_pilot(config, SIDE, from, 1);
  Unit d = viewer_unit(config, SIDE, POS);
  Unit e = viewer_pilot(config, SIDE, POS, 0);
  Unit f = viewer_pilot(config, SIDE, POS, 1);
  set_unit(config, SIDE, from, d);
  set_pilot(config, SIDE, from, e, 0);
  set_pilot(config, SIDE, from, f, 1);
  set_unit(config, SIDE, POS, a);
  set_pilot(config, SIDE, POS, b, 0);
  set_pilot(config, SIDE, POS, c, 1);
}

/* 00431920 */
void swap_pilots(s8 from, s8 sub) {
  Unit a = viewer_pilot(config, SIDE, from, sub);
  Unit b = viewer_pilot(config, SIDE, POS, 0);
  set_pilot(config, SIDE, from, b, sub);
  set_pilot(config, SIDE, POS, a, 0);
}

/* 00431A10 */
void remember_unit(void) {
  Unit k;
  k = viewer_unit(config, SIDE, POS);
  SAVED_UNIT.id.unit = k.id.unit;
  SAVED_UNIT.id.variant = k.id.variant;
}

/* 00431A60 */
Unit current_unit(void) { return viewer_unit(config, SIDE, POS); }

/* 00431A80 */
Unit current_pilot(void) { return viewer_pilot(config, SIDE, POS, SUB); }

/* 00431AB0 */
s16 current_slot(void) { return viewer_slot(config, SIDE, POS); }

/* 00431AD0 */
int needs_weapon(void) {
  switch (RAW_POS) {
  case 0:
  case 3:
  case 6:
    break;
  default:
    return 0;
  }
  if (SUB)
    return 0;
  if (different_unit(SAVED_UNIT, viewer_unit(config, SIDE, POS)))
    return 1;
  return (u8)slot_selectable(SIDE, POS) == 0;
}

/* 00431BA0 */
void set_position(s8 side, s8 pos) {
  SIDE = side;
  POS = pos;
}
