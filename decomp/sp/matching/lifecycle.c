#include "menu.h"
extern void resume_audio(void *);
extern void free_config(void), free_assets(void), free_background(void),
    free_options(void), free_widgets(void), free_viewer(void), end_scene(void);
extern int scene;
extern void update_scene(void);
extern u8 in_viewer;

/* 00432290 */
void viewer_leave(void) {
  free_config();
  free_assets();
  free_background();
  free_options();
  free_widgets();
  free_viewer();
  end_scene();
  in_viewer = 0;
  resume_audio(audio);
}

/* 004322F0 */
void update_viewer_scene(void) {
  if (scene == 73)
    update_scene();
}
