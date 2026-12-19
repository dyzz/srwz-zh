#include "sp.h"

/* 00430CE0 */
void *viewer_idle(void *cursor) { return cursor; }

/* 00430CF0 */
void clear_menu(void) {
  viewer_state[20] = 0;
  viewer_state[21] = 0;
  state_reset();
}

/* 00430D10 */
void state_reset(void) {
  viewer_state[11] = 0;
  viewer_state[22] = 0;
  viewer_state[9] = -1;
  viewer_state[23] = 0;
  viewer_state[24] = 0;
  viewer_state[25] = 0;
  viewer_state[26] = 0;
  viewer_state[27] = 0;
  viewer_state[28] = 0;
  viewer_state[29] = 0;
  viewer_state[30] = 0;
  viewer_state[190] = 0;
  viewer_state[350] = 0;
  menu_push(0);
  apply_config(config);
}

/* 00430DB0 */
void menu_push(signed char n) {
  viewer_state[1 + ++viewer_state[9]] = n;
  viewer_state[0] = 0;
}
