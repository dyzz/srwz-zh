#include "menu.h"
extern u8 frame_finish_flag;
extern int render_tail(int, int, int);

/* 00414CF0 */
int finish_viewer_frame(int cursor) {
  if (frame_finish_flag == 1)
    cursor = render_tail(cursor, 0, -20);
  return cursor;
}
