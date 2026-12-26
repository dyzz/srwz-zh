#include "ak.h"

/* 00302290 */
void measure_travel(Actor *a) {
  float x =
      a->staging.local.translation.v[0] - a->active.local.translation.v[0];
  float y =
      a->staging.local.translation.v[1] - a->active.local.translation.v[1];
  a->length = sqrtf(x * x + y * y);
  a->travel = 0.0f;
}
