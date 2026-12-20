#include "ak.h"

/* 002FD8E0 */
void setup_text_window(CueWindow *w, s16 x, s16 y, s16 width, s16 height,
                       u8 mode) {
  w->x = x;
  w->y = y;
  w->width = *cell_width;
  w->height = *cell_height;
  w->columns = width / w->width;
  w->active = mode;
}
