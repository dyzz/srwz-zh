#include "ak.h"

/* 0030B9A0 */
void restore_group(Battle *b) {
  float sign, orient;
  float scale;
  float height;
  u32 index;
  Turn *t = &turns[turn_index];
  Actors *targets;
  Shot *shot;
  u32 i;
  Actor *a;
  const Standby *where;
  SceneLayer *layer;
  Target *hit;
  int j;
  for (index = 0; index < t->count; index++) {
    SceneLayer *l = LAYER(b, index);
    if (l->script.op[l->script.current].code != 31)
      return;
    if (layer_busy(l))
      return;
#ifdef SRWZ_MAINLINE
    if (cues_busy()) {
      if (playback.skip) {
        release_cues();
        end_cue();
      } else
        return;
    }
#else
    if (playback.skip)
      release_cues();
    else if (cues_busy())
      return;
    end_cue();
#endif
  }
  targets = SIDE(b, (u8)(t->side ^ 1));
  j = 0;
  if (j < t->count) {
    scale = offscale;
    height = offheight;
    layer = b->layers;
    do {
      int allowed;
      shot = AT_INDEX(Shot, t->shots, j);
      allowed = !layer->locked;
      if (allowed) {
        i = 0;
        if (i < shot->hits.count) {
          hit = shot->hits.targets;
          do {

            int restore;
            if (hit->index >= 0) {
              a = &targets->actors[hit->index];
              a->state = 7;
              copy_transform(&a->active, &a->defaults);

              restore = hit->flag == 0 && hit->info->flag == 0;
              if (restore) {
                if (t->side)
                  sign = 1.0f;
                else
                  sign = -1.0f;
                a->active.local.scale.v[0] = scale * sign;
                a->active.local.translation.v[0] = 1.25f * (a->distance * sign);
                a->active.local.translation.v[1] = height;
              } else {
                where = &standby;
                if (t->side)
                  orient = 1.0f;
                else
                  orient = -1.0f;
                a->active.local.scale.v[0] = where->sx * orient;
                a->active.local.translation.v[0] = where->x * orient;
                a->active.local.translation.v[1] = where->y;
              }
            }

            i++;
            hit++;
          } while (i < shot->hits.count);
        }
      }
      j++;
      layer++;
    } while (j < t->count);
  }
  b->script.current++;
}
