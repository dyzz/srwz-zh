#include "sp.h"

/* 004315E0 */
int exit_requested(void) { return viewer_state.exit != 0; }

/* 004315F0 */
int start_requested(void) { return viewer_state.start != 0; }
