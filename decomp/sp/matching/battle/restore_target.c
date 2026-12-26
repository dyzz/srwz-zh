#include "ak.h"

/* 0030BC90 */
void restore_target(Battle *b) {
  float sign, orient;
  float scale;
  float height;
  int index = *params(b);
  SceneLayer *l = LAYER(b, index);

  Turn *t;
  if (l->script.op[l->script.current].code != 31)
    return;
  t = &turns[turn_index];
  if (index < t->count - 1) {
    Target *h = ((Hits *)(sizeof(Shot) * (u32)index + (u8 *)&t->shots[0].hits))
                    ->targets;
    int restore = h->flag == 0 && h->info->flag == 0;
    if (!restore) {
      SceneLayer *next = LAYER(b, index + 1);
      int allowed = !next->locked;
      if (allowed) {
        if (next->omit) {
          Program *p = &l->script;
          p->count = 0;
          p->used = 0;
          p->current = 0;
          queue_op(p, 12, 0);
          queue_op(p, 15, 0);
          next->script.current++;
          l->hidden = 1;
          next->hidden = 0;
          b->script.current++;
          b->script.current++;
          return;
        } else {
          tween_opacity(&b->fade, 0.0f, 1.0f, 5);
          b->script.current++;
        }
        return;
      }
    }
  }
  {
    Actors *targets;
    u32 i;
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
    targets = SIDE(b, (u8)(t->side ^ 1));
    i = 0;
    if (i < shot_hits(t, (u8)index)->count) {
      scale = offscale;
      height = offheight;
      do {
        Target *hit = &shot_hits(t, (u8)index)->targets[i];

        Actor *a;
        int restore;
        if (hit->index >= 0) {
          a = &targets->actors[hit->index];
          a->state = 7;
          copy_transform(&a->active, &a->defaults);
          a->tags[2] = l->tags[2];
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
            const Standby *where = &standby;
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
      } while (i < t->shots[(u8)index].hits.count);
    }
  }
  b->script.current++;
  b->script.current++;
}
