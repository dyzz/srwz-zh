#include "menu.h"
extern void open_mode(s8, s8, u8), accept_mode(void);
extern int tick_mode(void *), weapon_option(s16, s16);

/* 00430740 */
int mode_handler(int cursor) {
  switch (STEP) {
  case 0: {
    u8 flag = 0;
    if (!RAW_MODE)
      flag = (u8)weapon_option(viewer_unit(config, SIDE, POS).id.unit,
                               viewer_slot(config, SIDE, POS));
    open_mode(SIDE, viewer_state.mode, flag);
    viewer_state.mode_open = 1;
    DEPTH++;
    STEP++;
    break;
  }
  case 1:
    if (tick_mode(viewer_input)) {
      accept_mode();
      reset(1);
    }
    break;
  }
  return cursor;
}
