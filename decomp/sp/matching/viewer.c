#include "sp.h"

/* 00430CE0 */
int viewer_idle(int cursor) { return cursor; }

/* 00430CF0 */
void clear_menu(void) {
  viewer_state.exit = 0;
  viewer_state.start = 0;
  state_reset();
}

/* 00430D10 */
void state_reset(void) {
  viewer_state.sub = 0;
  viewer_state.stay = 0;
  viewer_state.top = -1;
  viewer_state.commit = 0;
  viewer_state.units = 0;
  viewer_state.pilots = 0;
  viewer_state.weapons = 0;
  viewer_state.mode_open = 0;
  viewer_state.actions = 0;
  viewer_state.depth = 0;
  viewer_state.options = 0;
  viewer_state.units_saved = 0;
  viewer_state.pilots_saved = 0;
  menu_push(0);
  apply_config(config);
}

/* 00430DB0 */
void menu_push(signed char n) {
  viewer_state.path[++viewer_state.top] = n;
  viewer_state.step = 0;
}
