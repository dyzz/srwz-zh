#include "ak.h"

/* 00307690 */
void color_band(HudBand *band, int color) {
  switch (color) {
  case 0:
    band->pattern.image.color[0] = 96;
    band->pattern.image.color[1] = 255;
    band->pattern.image.color[2] = 255;
    band->edge.image.color[0] = 0;
    band->edge.image.color[1] = 0;
    band->edge.image.color[2] = 128;
    break;
  case 1:
    band->pattern.image.color[0] = 255;
    band->pattern.image.color[1] = 96;
    band->pattern.image.color[2] = 96;
    band->edge.image.color[0] = 128;
    band->edge.image.color[1] = 0;
    band->edge.image.color[2] = 0;
    break;
  case 2:
    band->pattern.image.color[0] = 255;
    band->pattern.image.color[1] = 255;
    band->pattern.image.color[2] = 96;
    band->edge.image.color[0] = 128;
    band->edge.image.color[1] = 128;
    band->edge.image.color[2] = 0;
    break;
  case 3:
    band->pattern.image.color[0] = 96;
    band->pattern.image.color[1] = 255;
    band->pattern.image.color[2] = 96;
    band->edge.image.color[0] = 0;
    band->edge.image.color[1] = 128;
    band->edge.image.color[2] = 0;
    break;
  default:
    band->pattern.image.color[0] = 212;
    band->pattern.image.color[1] = 128;
    band->pattern.image.color[2] = 0;
    band->edge.image.color[0] = 212;
    band->edge.image.color[1] = 128;
    band->edge.image.color[2] = 0;
    break;
  }
}

/* 00307790 */
void init_lower_band(HudBand *band) {
  init_hud_bg(&band->bg, 144, 96);
  init_hud_pattern(&band->pattern, 144, 96, 0);
  init_hud_shade(&band->shade, 144, 96, 0);
  init_hud_edge(&band->edge, 144, 96, 0);
  init_hud_strip(&band->strip, 144, 96);
  init_hud_trim(&band->trim, 144, 0);
}

/* 00307820 */
void init_upper_band(HudBand *band) {
  init_hud_bg(&band->bg, -240, 96);
  init_hud_pattern(&band->pattern, -240, 96, 1);
  init_hud_shade(&band->shade, -240, 96, 1);
  init_hud_edge(&band->edge, -240, 96, 1);
  init_hud_strip(&band->strip, -240, 96);
  init_hud_trim(&band->trim, -144, 1);
}
