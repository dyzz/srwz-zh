#include "menu.h"

/* 0042EA90 */
void mask_viewer_input(void) {
  view_frame.ids.data[0] = 0;
  view_frame.ids.data[1] = 0;
  view_frame.ids.data[3] = 0;
  view_frame.ids.data[4] = 0;
  view_frame.ids.data[5] = 0;
  view_frame.ids.data[6] = 0;
  view_frame.ids.data[7] = 0;
  view_frame.ids.data[8] = 0;
  view_frame.ids.data[9] = 0;
  view_frame.ids.data[10] = 0;
  view_frame.keys.data[2] = 255;
  view_frame.keys.data[3] = 255;
  view_frame.keys.data[4] = 128;
  view_frame.keys.data[5] = 128;
  view_frame.keys.data[6] = 128;
  view_frame.keys.data[7] = 128;
}
