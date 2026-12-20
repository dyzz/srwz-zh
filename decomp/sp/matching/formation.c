#include "menu.h"
extern void open_formation(s8), set_formation(void *, s8, s8),
    close_formation(void);
extern int draw_formation(int, s16, s16, s16), tick_formation(void *),
    formation_choice(void);

/* 00430860 */
int formation_handler(int cursor) {
  switch (STEP) {
  case 0:
    open_formation(SIDE);
    STEP++;
    break;
  case 1:
    cursor = draw_formation(cursor, 0, 0, 40);
    switch ((s16)tick_formation(viewer_input)) {
    case -1:
      close_formation();
      pop();
      break;
    case 1:
      switch ((s16)formation_choice()) {
      case 0:
        set_formation(config, SIDE, 1);
        break;
      case 1:
        set_formation(config, SIDE, 2);
        break;
      case 2:
        set_formation(config, SIDE, 0);
        break;
      }
      close_formation();
      reset(1);
      break;
    }
    break;
  }
  return cursor;
}
