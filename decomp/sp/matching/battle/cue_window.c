#include "ak.h"

/* 002FD930 */
void init_cue_window(CueWindow *w, u16 x, u16 y, u16 width, u16 height, u16 dx,
                     u16 dy) {
  w->x = x;
  w->y = y;
  w->active = 0;
  w->width = *glyph_width = dx + *cell_width;
  w->height = *glyph_height = dy + *cell_height;
  w->columns = width / w->width;
}
