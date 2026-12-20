#include "menu.h"

/* 00431260 */
void reset(s8 keep) {
  if (keep == 1)
    snapshot(config);
  viewer_state.units_saved = 0;
  viewer_state.pilots_saved = 0;
  viewer_state.commit = 1;
  do {
    /* Pop until the root or a persistent support panel is reached. */
  } while ((pop() ? 0 : 1) && viewer_state.top);
  if (!viewer_state.stay)
    state_reset();
}
