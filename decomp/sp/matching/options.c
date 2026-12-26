#include "menu.h"
extern void open_options(int);
extern int draw_options(int, int), tick_options(void *);

/* 0042FA30 */
int options_handler(int cursor) {
  switch (STEP) {
  case 0:
    open_options(0);
    viewer_state.options = 1;
    STEP++;
  /* fall through */
  case 1:
    cursor = draw_options(cursor, 30);
    switch ((s16)tick_options(viewer_input)) {
    case -1:
      reset(1);
      break;
    case 3:
      menu_push(3);
      break;
    case 2:
      menu_push(4);
      break;
    case 4:
      menu_push(5);
      break;
    case 6:
      viewer_state.exit = 1;
      reset(1);
      break;
    }
    break;
  }
  return cursor;
}
