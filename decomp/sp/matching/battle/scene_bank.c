#include "ak.h"

/* 00306550 */
void request_bank(SceneLayer *s) {
  u8 *v = scene_args(s);
  load_bank(v[2], *(u16 *)v + 2);
  playback.waiting = 1;
  s->script.current++;
}

/* 003065B0 */
void await_bank(SceneLayer *s) {
  if (!bank_pending()) {
    playback.waiting = 0;
    s->script.current++;
  }
}

/* 003065F0 */
SceneLayer *construct_layer(SceneLayer *s, void *live, Transform *owner,
                            int mode) {
  s->owner = owner;
  s->part = 0;
  s->other = 0;
  s->type = 9;
  s->live = live;
  s->script.count = 0;
  s->script.used = 0;
  s->script.current = 0;
  queue_op(&s->script, 0, 0);
  return s;
}
