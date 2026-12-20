#include "weapon_choices.h"

/* 0027F3C0 / 0027F780 / 00285F50. Only called by collect_split_sources.
 * The first preferred weapon wins. Otherwise return -1 and write the last
 * candidate of the highest-priority nonempty class to the alternate slot. */
int choose_form(MapUnit *unit, int *alternate) {
  WeaponBits *info;
  int i, single, regular, grouped;
  FormSlot *slot;
  single = -1;
  regular = -1;
  grouped = -1;
  slot = unit->weapons;
  for (i = 0; i < 21; i++, slot++) {
    info = slot->info;
    if (weapon_available(slot)) {
      if (info->preferred)
        return i;
      if (!info->group) {
        if (info->one)
          single = i;
        else
          regular = i;
      } else
        grouped = i;
    }
  }
  if (single >= 0)
    *alternate = single;
  else if (regular >= 0)
    *alternate = regular;
  else if (grouped >= 0)
    *alternate = grouped;
  else
    *alternate = 0;
  return -1;
}
