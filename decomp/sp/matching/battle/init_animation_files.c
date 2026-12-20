#include "ak.h"

/* 002E9F40 */
void init_animation_files(Context *c) {
#ifndef SRWZ_MAINLINE
  init_data(&demo_files);
#endif
  load_animation_files(c);
  setup_text_window(&text_window, 0, 0, 640, 160, 1);
}
