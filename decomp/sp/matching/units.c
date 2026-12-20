#include "menu.h"

/* 0042FF20 */
int partner_handler(int cursor) {
  switch (STEP) {
  case 0:
    save_units();
    if (!viewer_state.units) {
      open_units((u8)viewer_state.side, POS, current_unit(), 1);
      viewer_state.units = 1;
      DEPTH++;
    }
    STEP++;
    break;
  case 1:
    switch ((s16)tick_units(viewer_input)) {
    case 1:
      set_partner(config, SIDE, POS, selected_unit());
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

/* 00430110 */
int unit_handler(int cursor) {
  switch (STEP) {
  case 0:
    save_units();
    if (!viewer_state.units) {
      open_units((u8)viewer_state.side, POS, current_unit(), 0);
      viewer_state.units = 1;
      DEPTH++;
    }
    STEP++;
    break;
  case 1:
    switch ((s16)tick_units(viewer_input)) {
    case 1:
      choose_unit(selected_unit());
      current_unit();
      current_pilot();
      menu_push(9);
      break;
    case 2:
      swap_units((u8)selected_unit().id.unit);
      menu_push(10);
      break;
    case -1:
      pop();
      break;
    }
    break;
  }
  return cursor;
}
