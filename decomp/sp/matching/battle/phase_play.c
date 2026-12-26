#include "ak.h"

/* 002E9C10 */
int phase_play(void) {
  int status;
  text_window.row = 0;
  text_window.column = 0;
  read_playback(&playback);
  text_window.active = 1;
  switch (battle_tick(&active_battle)) {
  case 0:
    status = 0;
    break;
  case 1:
    destroy_world(&active_battle);
    close_animation(&renderer);
    /* OP/ST can schedule another record without leaving playback. */
    if (context->alternate) {
      int step = playback.delta;
      int count;
      demo_cursor += step;
      count = ((DemoTable *)demo_files.data)->count;
      /* Large steps clamp at either end. A single step may finish the list. */
      if (step < -1 || step > 1) {
        if (demo_cursor < 0)
          demo_cursor = 0;
        else if (demo_cursor >= count)
          demo_cursor = count - 1;
        phase = phase_prepare;
        status = 0;
      } else if (demo_cursor >= count || demo_cursor < 0) {
        reset_data(&demo_files);
        stop_demo_sound();
        status = 2;
      } else {
        phase = phase_prepare;
        status = 0;
      }
    } else {
      status = 1;
      end_cue();
      stop_cues();
    }
    break;
  case 2:
    destroy_world(&active_battle);
    close_animation(&renderer);
    reset_data(&demo_files);
    stop_demo_sound();
    status = 1;
  }
  return status;
}
