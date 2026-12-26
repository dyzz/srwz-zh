#include "menu.h"
typedef struct {
  s16 x, y, w, h, w2, h2, pad, extra;
  int color, alpha, shadow;
  s16 w3, h3, size, unk;
  int color2;
  s16 dims[8], flag;
  s8 options[7];
} TextStyle;
extern TextStyle text_style;

/* 0013A3A0 */
void reset_text_style(void) {
  text_style.y = 0;
  text_style.x = 0;
  text_style.w = 22;
  text_style.h = 11;
  text_style.w2 = 22;
  text_style.h2 = 11;
  text_style.pad = 0;
  text_style.color = 0xffffff;
  text_style.w3 = 18;
  text_style.size = 16;
  text_style.color2 = 0xffffff;
  text_style.h3 = 11;
  text_style.unk = 0;
  text_style.options[0] = 0;
  text_style.alpha = 0x80808080;
  text_style.shadow = 0x80808080;
  text_style.options[6] = 0;
  text_style.flag = 0;
  text_style.dims[0] = 22;
  text_style.dims[1] = 11;
  text_style.dims[2] = 22;
  text_style.dims[3] = 11;
  text_style.dims[4] = 22;
  text_style.dims[6] = 22;
  text_style.dims[5] = 11;
  text_style.dims[7] = 11;
  text_style.options[1] = 0;
  text_style.options[2] = 0;
  text_style.options[3] = 0;
  text_style.options[4] = 0;
  text_style.options[5] = 0;
}
