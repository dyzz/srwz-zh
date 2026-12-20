#include "menu.h"
extern void open_pilots(Unit, u8, s8, Unit, s8, int);
extern int tick_pilots(void *);
extern Unit selected_pilot(void);
extern s8 source_position(void);
extern int source_sub(void);
static inline void after_pilot(void) {
  if ((u8)needs_weapon() == 1)
    menu_push(10);
  else
    finish_choice();
}

/* 00430310 */
int pilot_handler(int cursor) {
  switch (STEP) {
  case 0:
    if (!viewer_state.pilots_saved) {
      copy_settings(&PILOTS, config);
      viewer_state.pilots_saved = 1;
    }
    if (!viewer_state.pilots) {
      int direct = viewer_state.units_saved == 0 ? 1 : 0;
      open_pilots(current_unit(), (u8)viewer_state.side, POS, current_pilot(),
                  SUB, direct);
      viewer_state.pilots = 1;
      DEPTH++;
    }
    STEP++;
    break;
  case 1:
    switch ((s16)tick_pilots(viewer_input)) {
    case 1:
      choose_pilot(selected_pilot(), SUB);
      after_pilot();
      break;
    case 2:
      swap_pilots(source_position(), (s8)source_sub());
      after_pilot();
      break;
    case -1:
      pop();
      break;
    }
    break;
  }
  return cursor;
}
