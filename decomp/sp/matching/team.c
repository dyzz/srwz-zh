#include "menu.h"
extern void open_team(s8, s16), close_team(void);
extern int draw_team(int, int, int, int), tick_team(void *);
extern s16 team_choice(void);

/* 00430BB0 */
int team_handler(int cursor) {
  switch (STEP) {
  case 0: {
    short val = ((Team *)&((Settings *)config)->team)[SIDE].kind;
    open_team(SIDE, val);
  }
    STEP++;
    break;
  case 1:
    cursor = draw_team(cursor, 0, 0, 40);
    emit_hint(71, 0, 0);
    switch ((s16)tick_team(viewer_input)) {
    case -1:
      close_team();
      pop();
      break;
    case 1:
      set_team(config, SIDE, team_choice());
      close_team();
      reset(1);
      break;
    }
    break;
  }
  return cursor;
}
