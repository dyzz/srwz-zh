#include "widgets.h"
extern "C" {
extern ModePanel *mode_panel;
extern void setup_mode(ModePanel *, s8, s8, u8);

/* 00425750 */
void open_mode(s8 side, s8 mode, u8 flag) {
  mode_panel = new ModePanel;
  setup_mode(mode_panel, side, mode, flag);
}
}
