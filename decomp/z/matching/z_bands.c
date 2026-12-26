#include "ak.h"

/* 00301280 */
void init_lower_band(HudBand *band) {
  init_hud_bg(&band->bg, 144, 96);
  init_hud_shade(&band->shade, 144, 96, 0);
  band->shade.bank = 16;
  init_hud_edge(&band->edge, 144, 96, 0);
  init_hud_strip(&band->strip, 144, 96);
  init_hud_trim(&band->trim, 144, 0);
}

/* 00301300 */
void init_upper_band(HudBand *band) {
  init_hud_bg(&band->bg, -240, 96);
  init_hud_shade(&band->shade, -240, 96, 1);
  band->shade.bank = 16;
  init_hud_edge(&band->edge, -240, 96, 1);
  init_hud_strip(&band->strip, -240, 96);
  init_hud_trim(&band->trim, -144, 1);
}
