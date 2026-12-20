#include "menu.h"
extern u8 lock_input, focus_active;
extern int active_widget;

/* 00370520 */
void release_input(void) { lock_input = 0; }

/* 00370530 */
void reset_focus(void) {
  focus_active = 0;
  active_widget = 0;
}
