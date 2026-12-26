#include "menu.h"

/* 00431C80 */
int viewer_tick(int cursor) {
  int menu;
  /* Preserve the EE copy widths. The last two alignment bytes are not read. */
  view_frame.base = frame_default.base;
  view_frame.words.data[0] = frame_default.words.data[0];
  view_frame.words.data[1] = frame_default.words.data[1];
  view_frame.words.data[2] = frame_default.words.data[2];
  view_frame.words.data[3] = frame_default.words.data[3];
  view_frame.words.data[4] = frame_default.words.data[4];
  view_frame.words.data[5] = frame_default.words.data[5];
  view_frame.words.data[6] = frame_default.words.data[6];
  view_frame.words.data[7] = frame_default.words.data[7];
  view_frame.keys = frame_default.keys;
  view_frame.left = frame_default.left;
  view_frame.right = frame_default.right;
  view_frame.ids.data[0] = frame_default.ids.data[0];
  view_frame.ids.data[1] = frame_default.ids.data[1];
  view_frame.ids.data[2] = frame_default.ids.data[2];
  view_frame.ids.data[3] = frame_default.ids.data[3];
  view_frame.ids.data[4] = frame_default.ids.data[4];
  view_frame.ids.data[5] = frame_default.ids.data[5];
  view_frame.ids.data[6] = frame_default.ids.data[6];
  view_frame.ids.data[7] = frame_default.ids.data[7];
  view_frame.ids.data[8] = frame_default.ids.data[8];
  view_frame.ids.data[9] = frame_default.ids.data[9];
  view_frame.ids.data[10] = frame_default.ids.data[10];
  view_frame.flags.data[0] = frame_default.flags.data[0];
  view_frame.flags.data[1] = frame_default.flags.data[1];
  view_frame.flags.data[2] = frame_default.flags.data[2];
  view_frame.flags.data[3] = frame_default.flags.data[3];
  view_frame.flags.data[4] = frame_default.flags.data[4];
  view_frame.flags.data[5] = frame_default.flags.data[5];
  view_frame.flags.data[6] = frame_default.flags.data[6];
  view_frame.flags.data[7] = frame_default.flags.data[7];
  view_frame.flags.data[8] = frame_default.flags.data[8];
  view_frame.flags.data[9] = frame_default.flags.data[9];
  view_frame.flags.data[10] = frame_default.flags.data[10];
  view_frame.remaining = frame_default.remaining;
  clear_text_origin();
  if (transition_state)
    mask_viewer_input();
  prepare_viewer_frame();
  menu = menu_top();
  background_changed = 0;
  overlay_changed = 0;
  if ((u8)menu_needs_background(menu) == 1) {
    cursor = draw_background(cursor, 0);
    if ((u8)menu)
      reset_focus();
  }
  cursor = draw_panels(cursor);
  if (overlay_changed == 1) {
    mask_viewer_input();
    release_input();
    clear_hint();
  }
  cursor = menu_handlers[(u8)menu](cursor);
  cursor = finish_viewer_frame(cursor);
  mark_menu_dirty();
  mark_text_dirty();
  reset_text_style();
  return cursor;
}
