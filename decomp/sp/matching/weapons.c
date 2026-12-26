#include "menu.h"
extern void open_weapons(Unit, Unit, s8, s16, s8);
extern int tick_weapons(void *);
extern s16 selected_slot(void);

/* 004305B0 */
int weapon_handler(int cursor) {
  switch (STEP) {
  case 0:
    if (!viewer_state.weapons) {
      s16 slot;
      if (different_unit(SAVED_UNIT, viewer_unit(config, SIDE, POS)))
        slot = -1;
      else
        slot = current_slot();
      open_weapons(current_unit(), current_pilot(), POS, slot, SIDE);
      viewer_state.weapons = 1;
      DEPTH++;
    }
    STEP++;
    break;
  case 1:
    switch ((s16)tick_weapons(viewer_input)) {
    case 1:
      choose_slot(selected_slot());
      finish_choice();
      break;
    case -1:
      pop();
      break;
    }
    break;
  }
  return cursor;
}
