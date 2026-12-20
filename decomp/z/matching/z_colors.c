#include "ak.h"

/* 00301740 */
void color_band(HudBand *band, int color) {
  switch (color) {
  case 1:
    band->shade.image.color[0] = 128;
    band->shade.image.color[1] = 0;
    band->shade.image.color[2] = 0;
    break;
  case 2:
    band->shade.image.color[0] = 128;
    band->shade.image.color[1] = 128;
    band->shade.image.color[2] = 0;
    break;
  case 3:
    band->shade.image.color[0] = 0;
    band->shade.image.color[1] = 128;
    band->shade.image.color[2] = 0;
    break;
  default:
    band->shade.image.color[0] = 0;
    band->shade.image.color[1] = 0;
    band->shade.image.color[2] = 128;
    break;
  }
}

/* 003017D0 */
void set_hud_color(Hud *h, int color) {
  color_band(&h->lower, color);
  color_band(&h->upper, color);
  {
    int hi = (u8)color / 16;
    int lo = (u8)color % 16;
    h->nameplate.image.m[2] = hi + lo * 8;
  }
}
