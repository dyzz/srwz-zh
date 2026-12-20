#include "ak.h"

/* 00303200 */
void destroy_actor(Actor *a) {
  reset_data(a->payload);
  release_actor(a);
  a->live = 0;
}

/* 00303240 */
void count_scene(SceneLayer *s) { s->delay -= (s8)!playback.lock; }

/* 00303270 */
int attach_cutin(SceneLayer *s, int bank) {
  u8 *tags;
  u8 layer;
  int result = 0;
  if (s->missing)
    return result;
  if ((u8)bank != 7 && (u8)bank != 8)
    return result;
  if (s->other)
    return result;
  s->other = free_part(&renderer);
  s->other->cursor.groupId = 0;
  layer = s->tags[2];
  tags = (u8 *)&s->other->cursor;
  tags[0] = bank;
  tags[1] = layer;
  s->other->loops = 1;
  bind_part(s->other, s->part_parent, s->info->transform, 0);
  result = 1;
  return result;
}
