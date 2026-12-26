#include "ak.h"

/* 002FD9A0 */
void cue_text(CueWindow *w, const char *text, s8 col, s8 row, int option) {
  u16 len;
  if (w->active == 1)
    return;
  w->column = col < 0 ? w->column : col;
  w->row = row < 0 ? w->row : row;
  len = byte_length(text);
  set_draw_offset(text, w->x + w->column * w->width - 320,
                  w->y + w->row * w->height - 112);
  w->column += (u8)(len >> 1);
}

/* 002FDA80 */
void next_row(CueWindow *w) {
  w->column = 0;
  w->row++;
}
