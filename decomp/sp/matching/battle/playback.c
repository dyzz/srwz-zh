#include "ak.h"

/* 002FD710 */
void reset_playback(Playback *p, u8 kind, u8 start) {
  p->delta = 1;
  p->noExit = 0;
  p->waiting = 1;
  p->skip = 0;
  p->exit = 0;
  p->ending = 0;
  p->clock = 0;
  p->lock = 0;
  p->startKey = start;
  p->special = kind;
}

/* 002FD740 */
void read_normal_keys(Playback *p) {
  /* Edge-triggered cross requests an exit. Holding circle bypasses the
   * half-rate lock. */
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

/* 002FD7C0 */
void read_special_keys(Playback *p) {
  if (p->startKey) {
    if (battle_keys.pressed & 0x800)
      p->exit = 2;
  } else if (battle_keys.pressed & 0x40)
    p->exit = 2;
  p->clock++;
  if (p->clock & 1)
    p->lock = 1;
  else
    p->lock = 0;
}

/* 002FD840 */
void read_playback(Playback *p) {
  p->lock = 1;
  p->skip = 0;
  if (p->special)
    read_special_keys(p);
  else
    read_normal_keys(p);
}

/* 002FD890 */
void set_draw_offset(const char *text, s16 x, s16 y) {
  *draw_x = x;
  *draw_y = y;
  draw_text_run(text, 0, 0x81f5, 0);
}

/* 002FD8B0 */
int finish(int frame) {
  mark_text_dirty();
  return draw_end(frame, 0);
}
