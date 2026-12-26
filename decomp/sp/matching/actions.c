#include "menu.h"
extern void open_actions(s8, int);
extern int tick_actions(void *);

/* 004309D0 */
int actions_handler(int cursor) {
  switch (STEP) {
  case 0:
    if (!viewer_state.actions) {
      /* settings_handler pushes 13 only for positions 3, 6 and 4. */
      int n;
      switch (RAW_POS) {
      case 3:
        n = 1;
        break;
      case 6:
        n = 2;
        break;
      case 4:
        n = 0;
        break;
      }
      open_actions(SIDE, n);
      viewer_state.actions = 1;
      viewer_state.stay = 1;
    }
    STEP++;
    break;
  case 1:
    switch ((s16)tick_actions(viewer_input)) {
    case -1:
      viewer_state.stay = 0;
      reset(1);
      sound(7);
      break;
    case 1:
      menu_push(8);
      break;
    case 2:
      SUB = 0;
      menu_push(9);
      break;
    case 3:
      SUB = 1;
      menu_push(9);
      break;
    case 4:
      menu_push(10);
      break;
    case 5:
      if (RAW_POS == 3)
        viewer_state.mode = 5;
      else
        viewer_state.mode = 6;
      menu_push(11);
      break;
    case 6:
      menu_push(7);
      break;
    }
    break;
  }
  return cursor;
}
