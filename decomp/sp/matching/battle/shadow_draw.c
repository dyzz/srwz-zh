#include "ak.h"

/* 00306D20 */
int tick_shadow(Shadow *s) {
  Actor *a;
  float opacity;
  if (!(facing_side(&active_battle, 0)->team->flags & 1))
    return 0;
  a = AT_INDEX(Actor, actor_groups[s->tags[3]].actors, s->tags[0]);
  if (a->shadow_ticks > -1) {
    if (a->shadow_ticks > 0)
      a->shadow_ticks -= (u8)!playback.lock;
    opacity = a->shadow_ticks / 30.0f;
  } else if (a->frame > 0) {
    u8 elapsed = a->frames - a->frame;
    if (elapsed < 6)
      opacity = (5 - elapsed) / 5.0f;
    else if (a->frame < 6)
      opacity = (5 - a->frame) / 5.0f;
    else
      opacity = 0.0f;
  } else
    opacity = 1.0f;
  s->sprite.color[3] = (u32)(128.0f * opacity);
  sprite_transform(&s->transform, &s->sprite);
  combine_matrix(&s->transform, s->owner);
  draw_node(&renderer, &s->transform, &s->sprite);
  return 0;
}
