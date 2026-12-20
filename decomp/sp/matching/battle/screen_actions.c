#include "ak.h"

/* 00308450 */
void wait_actors(Battle *b) {
  int side, pos;
  for (side = 0; side < 2; side++) {
    Actors *a = SIDE(b, side);
    for (pos = 0; pos < 4; pos++)
      if (a->actors[pos].state != 4)
        return;
  }
  b->script.current++;
}

/* 003084B0 */
void setup_screen(Battle *b) {
  init_fade(&b->fade, b, &b->transform, 0);
  init_mist(&b->overlay, b, &b->transform, 0);
  b->script.current++;
}

/* 00308510 */
void mist_command(Battle *b) {
  s8 *p = (s8 *)b->script.op[b->script.current].args;
  set_mist(&b->overlay, p[0], p[1]);
  b->script.current++;
}

/* 00308560 */
void await_mist(Battle *b) {
  if (b->overlay.state == 0)
    b->script.current++;
}

/* 00308580 */
void fade_command(Battle *b) {
  u8 *p = b->script.op[b->script.current].args;
  tween_opacity(&b->fade, (float)(u32)p[0] / 128.0f, (float)(u32)p[1] / 128.0f,
                p[2]);
  if (p[3])
    playback.noExit = 1;
  b->script.current++;
}

/* 00308680 */
void await_fade(Battle *b) {
  if (b->fade.state == 0)
    b->script.current++;
}
