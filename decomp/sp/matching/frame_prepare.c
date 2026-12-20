#include "menu.h"
extern u8 frame_marks[18];
extern u8 begin_flag;
extern s16 chosen_id, pending_id;
extern void reset_key_state(void *);

/* 00414D60 */
void prepare_viewer_frame(void) {
  frame_marks[0] = 0;
  frame_marks[6] = 0;
  begin_flag = 1;
  frame_marks[12] = 0;
  chosen_id = -1;
  pending_id = -1;
  reset_key_state(viewer_input);
}
