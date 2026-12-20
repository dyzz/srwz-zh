#include "menu.h"
extern u8 frame_finish_flag;
extern int tick_notification(void *);

/* 00414CA0 */
void reset_key_state(void *input) {
  if (frame_finish_flag == 1) {
    if (tick_notification(input))
      frame_finish_flag = 0;
    mask_viewer_input();
  }
}
