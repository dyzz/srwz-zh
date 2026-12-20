#include "sp.h"

/* 004311F0 */
int menu_top(void) { return viewer_state.path[viewer_state.top]; }

/* 00431210 */
void apply_menu(void) {
  snapshot(config);
  viewer_state.units_saved = 0;
  viewer_state.commit = 1;
  viewer_state.pilots_saved = 0;
  apply_config(config);
}
