#include "ak.h"

/* 00301FE0 */
void tick_shake(Actor *a, Sprite *sprite) {
  s16 random = (u16)next_random();
  float f, d;
  if (a->frame < a->ramp) {
    f = ease_value((float)(int)a->frame / (float)(u32)a->ramp);
    d = f * (f * (f * (300.0f * f)));
  } else if (a->frame < a->frames - a->ramp) {
    d = 300.0f;
    f = 1.0f;
  } else {
    f = ease_value((float)(s16)(a->frames - a->frame) / (float)(u32)a->ramp);
    d = f * (f * (f * (300.0f * f)));
  }
  if (d < 1.0f)
    d = 1.0f;
  sprite->color[3] = (u32)((float)(u32)sprite->color[3] * (1.0f - f));
  d *= a->frame & 1 ? 1.0f : -1.0f;
  d += f * (f * (f * ((float)(random / 2048) * f)));
  sprite->x += (s16)d;
  {
    u32 step = (playback.lock ? 0 : 1);
    int frame = a->frame;
    frame -= step;
    a->frame = frame;
  }
}
