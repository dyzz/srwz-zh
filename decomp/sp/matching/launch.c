#include "menu.h"
extern void prepare_playback(void *, void *, int);
extern u8 launch_state[];
extern u16 battle_scene_id;
extern int scene, return_scene, saved_scene, saved_return;

/* 00440720 */
void launch_viewer_battle(void *request) {
  prepare_playback(request, launch_state, 0);
  battle_scene_id = 99;
  saved_scene = scene;
  saved_return = return_scene;
  return_scene = 54;
  scene = 52;
}
