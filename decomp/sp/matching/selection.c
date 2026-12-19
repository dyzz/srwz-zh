#include "sp.h"

/* 00412E40 */
Unit viewer_unit(Settings *cfg, s8 side, s8 pos) {
  return member(&cfg->team[side], pos)->key;
}

/* 00412EA0 */
s16 viewer_slot(Settings *cfg, s8 side, s8 pos) {
  return member(&cfg->team[side], pos)->slot;
}
