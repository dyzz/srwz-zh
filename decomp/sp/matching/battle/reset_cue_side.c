#include "ak.h"

/* 002EFD60 */
void reset_cue_side(CueSide *side) {
  side->main = 0;
  side->members[0] = 0;
  side->members[1] = 0;
  side->members[2] = 0;
  side->previous = 0;
#ifdef SRWZ_MAINLINE
  side->mode = 0;
#endif
  side->bundles[0].header = 0;
  side->bundles[1].header = 0;
  side->bundles[2].header = 0;
  side->team = 0;
}
