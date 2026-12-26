#include "widgets.h"
extern "C" {
extern WeaponPanel *weapon_panel;
extern s16 weapon_slide;
extern void setup_weapons(WeaponPanel *, Unit, Unit, s8, s8),
    select_slot(WeaponPanel *, s16);

/* 00436500 */
void open_weapons(Unit unit, Unit pilot, s8 pos, s16 slot, s8 side) {
  weapon_panel = new WeaponPanel;
  setup_weapons(weapon_panel, unit, pilot, pos, side);
  select_slot(weapon_panel, slot);
  weapon_slide = 6;
}
}
