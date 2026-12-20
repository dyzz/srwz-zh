#include "menu.h"
extern void update_scene(void), fade_view(int, int, int, int, int);
extern int fade_done(void);
extern int audio_busy(void *);
extern void launch_viewer_battle(void *);

/* 00432090 */
int viewer_transition(void) {
  if (transition_state == 1) {
    update_scene();
    fade_view(18, 0, 99, -1, -1);
    transition_state = 2;
    return 0;
  }
  if (transition_state == 2 && !(s16)audio_busy(audio)) {
    fade_view(1, 30, 99, 128, 0);
    transition_state = 3;
  }
  if (transition_state) {
    release_input();
    clear_hint();
    if (fade_done() == 1) {
      switch (transition_state) {
      case 3:
        transition_state = 0;
        break;
      case 4:
        fade_view(18, 0, 99, -1, -1);
        return 1;
      case 5:
        if (!(s16)audio_busy(audio)) {
          launch_viewer_battle((u8 *)config + 318);
          clear_menu();
          transition_state = 1;
        }
        fade_view(18, 0, 99, -1, -1);
        break;
      }
    }
    return 0;
  }
  if ((u8)start_requested() == 1) {
    fade_view(2, 30, 99, 0, 128);
    transition_state = 5;
  }
  if ((u8)exit_requested() == 1) {
    fade_view(2, 30, 99, 0, 128);
    stop(audio);
    transition_state = 4;
  }
  return 0;
}
