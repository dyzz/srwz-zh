#include "menu.h"
extern void begin_error(int, int, int, int),
    add_error(void *, int, int, int, int), append_error(void *, int, int, int),
    show_error(int, int, int, int);
extern void *error_side[], *error_unit[], *error_slot[], *error_reason[];
extern u8 frame_finish_flag;

/* 00414BA0 */
void error_msg(void) {
  begin_error(2, 1, -1, 97);
  add_error(error_side[diagnosis[1]], 5, 0, 0, 0);
  append_error(error_unit[diagnosis[0]], 5, 0, 0);
  append_error(error_slot[diagnosis[2]], 5, 0, 0);
  add_error(error_reason[diagnosis[3]], 5, 0, 0, 0);
  show_error(1, 400, 92, 0);
  frame_finish_flag = 1;
}
