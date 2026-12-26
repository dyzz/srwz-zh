#include "menu.h"

/* 00412DC0 */
Unit viewer_pilot(Settings *cfg, s8 side, s8 pos, s8 sub) {
  return member(&cfg->team[side], pos)->pilots[sub];
}
