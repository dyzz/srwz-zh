#include "ak.h"

/* 002EFB80 */
u8 any_cue(Cue *p) {
  u8 busy = 0;
  int i;
  for (i = 0; i < 2; i++) {
    if (p[i].state > 0) {
      busy = 1;
      break;
    }
    if (channel_pending(i)) {
      busy = 1;
      break;
    }
  }
  return busy;
}

/* 002EFC00 */
u8 matching_cue(Cue *p, u8 id) {
  u8 busy = 0;
  int i;
  for (i = 0; i < 2; i++) {
    if (p[i].id == id) {
      if (p[i].state > 0) {
        busy = 1;
        break;
      }
      if (channel_pending(i)) {
        busy = 1;
        break;
      }
    }
  }
  return busy;
}
