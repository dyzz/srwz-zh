#include "ak.h"

/* 00302460 */
void render_actor(Actor *a) {
  if (!a->anim)
    return;
  if (a->state == 6)
    return;
  if (a->state == 5) {
    Cursor *anim = &a->anim->cursor;
    s8 pose = -1;
    u8 skip = 0;
    float left;
    if (a->motion.begin) {
      float delta, sx, start;
      measure_travel(a);
      if (a->motion.fast_start)
        a->motion.speed = 14;
      else
        a->motion.speed = 0;
      a->motion.begin = 0;
      a->motion.step = 1;
      start = a->active.local.translation.v[0];
      delta = a->staging.local.translation.v[0] - start;
      sx = a->active.local.scale.v[0];
      /* Outside +/-160, set tag 6 on the new tree (sound gating). */
      if (!(a->length <= 60.0f) && !a->motion.no_start_pose) {
        if (delta * sx < 0.0f)
          pose = 2;
        else
          pose = 4;
        if (!(start <= 160.0f) || start < -160.0f)
          skip = 1;
      }
    }
    if (!playback.lock)
      a->travel += travel_steps[a->motion.speed].step;
    left = a->length - a->travel;
    if (a->motion.instant || left < 0.01f) {
      a->travel = a->length;
      pose = -1;
      a->state = 4;
      copy_transform(&a->active, &a->staging);
    } else if (a->motion.step == 1 &&
               !(travel_steps[a->motion.speed].remaining <= left)) {
      if (a->motion.coast)
        a->motion.step = 0;
      else
        a->motion.step = -1;
      if (!a->motion.no_end_pose) {
        float x;
        if (anim->groupId == 2)
          pose = 3;
        else if (anim->groupId == 4)
          pose = 5;
        x = a->staging.local.translation.v[0];
        if (!(x <= 160.0f) || x < -160.0f)
          skip = 1;
      }
    }
    if (pose > -1 && pose != anim->groupId) {
      Part *p;
      release_part(a->anim);
      a->anim = free_part(&renderer);
      p = a->anim;
      p->cursor.groupId = pose;
      {
        u8 slot = a->tags[0];
        p->cursor.bank = a->tags[3];
        p->cursor.actor = slot;
      }
      p = a->anim;
      p->tag_override = skip ? 1 : 0;
      p->delay = 0;
      a->anim->loops = -1;
      bind_part(a->anim, a, &a->transform, 0);
    }
    if (!playback.lock) {
      s8 index = (s8)a->motion.speed + a->motion.step;
      if (index > 14)
        a->motion.speed = 14;
      else if (index < 0)
        a->motion.speed = 0;
      else
        a->motion.speed = index;
    }
    interpolate_pose(a, &a->defaults);
    copy_transform(&a->combined, &a->defaults);
    combine_matrix(&a->combined, (Transform *)a->scene->pose);
    copy_transform(&a->transform, &a->combined);
  } else {
    copy_transform(&a->combined, &a->active);
    combine_matrix(&a->combined, (Transform *)a->scene->pose);
    copy_transform(&a->defaults, &a->active);
    copy_transform(&a->transform, &a->combined);
  }
  tick_part(a->anim);
  if (a->shadow)
    tick_shadow(a->shadow);
}
