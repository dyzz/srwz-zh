#include "sp.h"

/* 004326F0 */
Weapon *weapon_record(s16 unit, s16 slot) {
  if (unit == -1 || slot == -1 || slot >= 21)
    return 0;
  return &weapons[slots[unit][slot]];
}
