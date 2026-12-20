#include "ak.h"

/* 00301760 */
void tween_opacity(Node *n, float from, float to, u16 time) {
  n->state = 1;
  n->color[0] = 0.0f;
  n->color[1] = 0.0f;
  n->color[2] = 0.0f;
  n->from = from;
  n->to = to;
  n->duration = time;
  n->elapsed = 0;
}

/* 00301790 */
void reset_fade(Node *n) {
  n->state = 0;
  init_surface(n->surface);
  n->color[0] = 0.0f;
  n->color[1] = 0.0f;
  n->color[2] = 0.0f;
  n->from = 1.0f;
  n->to = 1.0f;
  n->duration = 1;
  n->elapsed = 0;
}

/* 003017E0 */
float opacity(Node *n) {
  scratch_fraction = (float)(u32)n->elapsed / (float)(u32)n->duration;
  return n->from + scratch_fraction * (n->to - n->from);
}

/* 00301880 */
void fade_idle(Node *n) {}

/* 00301890 */
void step_fade(Node *n) {
  n->elapsed += (u8)(!playback.lock);
  if (n->elapsed == n->duration)
    n->state = 0;
}

/* 003018D0 */
Node *init_fade(Node *n, Battle *parent, Transform *owner, int mode) {
  n->owner = owner;
  reset_fade(n);
  n->type = 7;
  n->live = parent;
  n->tags[0] = parent->tags[0];
  n->tags[1] = parent->tags[1];
  n->tags[2] = parent->tags[2];
  n->tags[3] = parent->tags[3];
  n->tags[4] = parent->tags[4];
  n->tags[5] = parent->tags[5];
  n->tags[6] = parent->tags[6];
  n->tags[7] = parent->tags[7];
  return n;
}

/* 00301960 */
int tick_fade(Node *n) {
  float f = opacity(n);
  if (0.0f < f) {
    n->surface[23] = (u8)(u32)(128.0f * f);
    draw_node(&renderer, &n->transform, n->surface);
  }
  switch (n->state) {
  case 0:
    fade_idle(n);
    break;
  case 1:
    step_fade(n);
    break;
  default:
    script_error(fade_error, fade_source, 154);
    break;
  }
  return 0;
}
