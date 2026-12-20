#include "ak.h"

/* 003022F0 */
void face_actor(Actor *a, float sign) {
  if (a->guest || a->slot < 0) {
    Pose *p = &a->staging.local;
    copy_transform(&a->staging, &overlay_default);
    p->translation.v[0] = a->distance;
    p->translation.v[1] += offheight;
    p->translation.v[2] += offdepth;
    p->scale.v[0] = p->scale.v[0] * offscale;
    p->scale.v[1] = p->scale.v[1] * offscale;
    p->translation.v[0] *= sign;
    p->scale.v[0] *= sign;
    set_actor_parts(a, 0, 1, 0, 0, 1);
    a->state = 5;
  } else
    a->state = 4;
}
