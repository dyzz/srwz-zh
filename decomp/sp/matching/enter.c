#include "menu.h"
extern void pause_audio(void *);
extern void reset_screen(void), start_assets(void), load_viewer(void),
    init_config(void), init_settings(void), init_background(void),
    init_options(void), init_input(void), init_widgets(void), init_audio(void),
    begin_scene(void);
extern s16 settings_hint;
extern u8 in_viewer;

/* 00431BC0 */
void viewer_enter(int normal) {
  pause_audio(audio);
  normal_viewer = normal != 0;
  settings_hint = (u8)(normal_viewer == 1 ? 64 : 65);
  reset_screen();
  start_assets();
  load_viewer();
  init_config();
  init_settings();
  init_background();
  init_options();
  init_input();
  init_widgets();
  transition_state = 1;
  init_audio();
  begin_scene();
  clear_menu();
  menu_push(2);
  in_viewer = 1;
}
