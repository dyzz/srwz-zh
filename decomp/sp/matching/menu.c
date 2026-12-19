#include "sp.h"

/* 004311F0 */
int menu_top(void) { return viewer_state[viewer_state[9] + 1]; }

/* 00431210 */
void apply_menu(void) {
  snapshot(config);
  viewer_state[190] = 0;
  viewer_state[23] = 1;
  viewer_state[350] = 0;
  apply_config(config);
}
