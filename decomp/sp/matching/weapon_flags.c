#include "menu.h"

/* 00432A20 */
int weapon_option(s16 unit, s16 slot) {
  Weapon *w = weapon_record(unit, slot);
  if (w->wide)
    return 1;
  if (w->tri)
    return 1;
  return 0;
}

/* 00432A70 */
u8 attack_flags(s16 unit, s16 slot) {
  Weapon *w;
  u8 mask;
  if (slot < 0 || slot >= 21)
    return 0;
  w = weapon_record(unit, slot);
  if (!w)
    return 0;
  mask = 0;
  if (w->other)
    mask |= 1;
  if (w->wide)
    mask |= 2;
  if (w->tri)
    mask |= 4;
  if (w->combo)
    mask |= 8;
  return mask;
}
