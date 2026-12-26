#include "widgets.h"
extern "C" {
extern WeaponPanel *weapon_panel;
extern int weapon_help_active(WeaponPanel *);
extern void step_weapon_help(WeaponPanel *, void *);
extern s16 get_slot(WeaponPanel *);

/* 00436710 */
int tick_weapons(void *input) {
  if (weapon_help_active(weapon_panel)) {
    step_weapon_help(weapon_panel, input);
    return 0;
  }
  return (s16)weapon_panel->tick(input);
}

/* 00436780 */
s16 selected_slot(void) {
  if (weapon_panel == 0)
    return -1;
  else
    return get_slot(weapon_panel);
}

/* 004367C0 */
void close_weapons(void) {
  if (weapon_panel)
    delete weapon_panel;
  weapon_panel = 0;
}
}
