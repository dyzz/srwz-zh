#include "ak.h"

/* 00301E40 */
void release_actor(Actor *a) {
  if (a->anim) {
    release_part(a->anim);
    a->anim = 0;
  }
  if (a->shadow) {
    detach_shadow(a->shadow);
    a->shadow = 0;
  }
}

/* 00301E90 */
void bind_scene(Actor *a, LayerInfo *scene, u8 mode) {
  a->scene = scene;
  a->scene->reset = mode;
}

/* 00301EA0 */
void interpolate_pose(Actor *a, Transform *out) {
  actor_fraction = a->travel / a->length;
  copy_transform(out, &a->active);
  out->local.translation.v[0] =
      a->active.local.translation.v[0] +
      actor_fraction * (a->staging.local.translation.v[0] -
                        a->active.local.translation.v[0]);
  out->local.translation.v[1] =
      a->active.local.translation.v[1] +
      actor_fraction * (a->staging.local.translation.v[1] -
                        a->active.local.translation.v[1]);
  out->local.translation.v[2] =
      a->active.local.translation.v[2] +
      actor_fraction * (a->staging.local.translation.v[2] -
                        a->active.local.translation.v[2]);
  out->local.scale.v[0] = a->active.local.scale.v[0] +
                          actor_fraction * (a->staging.local.scale.v[0] -
                                            a->active.local.scale.v[0]);
  out->local.scale.v[1] = a->active.local.scale.v[1] +
                          actor_fraction * (a->staging.local.scale.v[1] -
                                            a->active.local.scale.v[1]);
}

/* 00301FC0 */
void clear_shake(Actor *a) {
  a->member = 0;
  a->frame = 0;
  a->frames = 0;
  a->ramp = 0;
  a->shadow_ticks = -1;
}
