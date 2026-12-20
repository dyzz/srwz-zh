#include "ak.h"
static inline Hits *hits_at(Turn *t, u8 index) {
  /* The list starts within a shot. Successive lists are a full shot apart. */
  return (Hits *)(sizeof(Shot) * index + (u8 *)&t->shots[0].hits);
}

/* 0030C140 */
void relay_layer(Battle *b) {
  int index = *b->script.op[b->script.current].args;
  SceneLayer *l = LAYER(b, index);
  float sign;
  Turn *t;
  if (l->script.op[l->script.current].code != 31)
    return;
  t = &turns[turn_index];
  if (index < t->count - 1) {
    /* A non-final layer hands off to the next program before the world
     * advances. */
    Program *script = &l->script;
    script->count = 0;
    script->used = 0;
    script->current = 0;
    queue_op(script, 12, 0);
    queue_op(script, 15, 0);
    LAYER(b, index + 1)->script.current++;
  } else {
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
    if (i < hits_at(t, (u8)index)->count) {
      float scale = offscale;
      float y = offheight;
      do {
        Target *hit = &hits_at(t, (u8)index)->targets[i];

        Actor *actor;
        int restore;
        if (hit->index >= 0) {
          actor = &targets->actors[hit->index];
          actor->state = 7;
          copy_transform(&actor->active, &actor->defaults);
          restore = hit->flag == 0 && hit->info->flag == 0;
          if (restore) {
            if (t->side)
              sign = 1.0f;
            else
              sign = -1.0f;
            actor->active.local.scale.v[0] = scale * sign;
            actor->active.local.scale.v[1] = 1.0f;
            actor->active.local.translation.v[0] = actor->distance * sign;
            actor->active.local.translation.v[1] = y;
          } else {
            /* Recover the current pose from coordinates centered on 2048.
             * Only the horizontal displacement is halved here. */
            actor->active.local.scale.v[0] =
                actor->scripted.local.scale.v[0] < 0.0f ? -1.0f : 1.0f;
            actor->active.local.scale.v[1] = 1.0f;
            actor->active.local.translation.v[0] =
                (((Vector *)&actor->scripted.world.m)[3].v[0] - 2048.0f) / 2.0f;
            actor->active.local.translation.v[1] =
                ((Vector *)&actor->scripted.world.m)[3].v[1] - 2048.0f;
          }
        }
        i++;
      } while (i < t->shots[(u8)index].hits.count);
    }
  }
  b->script.current++;
}
