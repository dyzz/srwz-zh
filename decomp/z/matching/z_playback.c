#include "ak.h"

/* 002F7730 */
void reset_playback(Playback *p, u8 kind) {
  p->noExit = 0;
  p->waiting = 1;
  p->skip = 0;
  p->exit = 0;
  p->ending = 0;
  p->clock = 0;
  p->lock = 0;
  p->special = kind;
}

/* 002F7760 */
void read_playback(Playback *p) {
  p->lock = 1;
  p->skip = 0;
  /* Alternate records only honor the exit button. Holding fast-forward
   * during ordinary playback bypasses the alternating tick lock. */
  if (p->special) {
    if (battle_keys.pressed & 0x800)
      p->exit = 2;
    p->clock++;
    if (p->clock & 1)
      p->lock = 1;
    else
      p->lock = 0;
  } else {
    if ((battle_keys.pressed & 0x40) && !p->noExit)
      p->exit = 1;
    p->clock++;
    if (battle_keys.held & 0x20) {
      p->skip = 1;
      p->lock = 0;
    } else if (p->clock & 1)
      p->lock = 1;
    else
      p->lock = 0;
  }
}

/* 002F7840 */
void set_draw_offset(const char *text, s16 x, s16 y) {
  *draw_x = x;
  *draw_y = y;
  draw_text_run(text, 0, 0x81f5, 0);
}

/* 002F7860 */
int finish(int frame) {
  mark_text_dirty();
  return draw_end(frame, 0);
}
