#include "sp.h"

/* 004315E0 */
int exit_requested(void) { return viewer_state[20] != 0; }

/* 004315F0 */
int start_requested(void) { return viewer_state[21] != 0; }
