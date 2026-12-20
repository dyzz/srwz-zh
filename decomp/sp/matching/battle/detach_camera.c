#include "ak.h"

/* 00307D00. Historical symbol retained. The node owns the HUD. */
void detach_camera(Hud *n) { n->live = 0; }
