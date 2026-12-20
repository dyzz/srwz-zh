#include "ak.h"

/* 002E36E0 */
void open_animation(Context *c, int first) {
  playback_phase = 0;
  bind_animation(&renderer, c, first);
  world_store = 0;
  get_store();
  release_cues();
  /* OP0 is the default, including indices other than 1 and 2. */
  if (c->alternate) {
    switch (c->cue_b) {
    case 1:
      request_demo(&demo_files, op1_seg, op1_bin);
      break;
    case 2:
      request_demo(&demo_files, op2_seg, op2_bin);
      break;
    default:
      request_demo(&demo_files, op0_seg, op0_bin);
      break;
    }
    demo_cursor = 0;
  }
}
