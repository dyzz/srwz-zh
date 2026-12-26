#include "ak.h"

/* 00306BB0 */
void release_scene(SceneLayer *l) {
  int i;
  for (i = 0; i < 3; i++)
    reset_data(l->entries[i]);
  reset_data(l->payload[2]);
  reset_data(l->payload[1]);
  reset_data(l->payload[0]);
  if (l->part) {
    release_part(l->part);
    l->part = 0;
  }
  if (l->other) {
    release_part(l->other);
    l->other = 0;
  }
  l->info->active = 0;
  l->live = 0;
}

/* 00306C60 */
Shadow *init_shadow(Shadow *s, Parent *parent, Transform *owner, int mode) {
  Parent *from;
  s->owner = owner;
  s->type = 10;
  effect_init(&s->sprite, (s16)(s->w << 5), (s16)(s->h << 5), s->z);
  s->bank = 11;
  s->live = parent;
  from = s->live;
  s->tags[0] = from->tags[0];
  s->tags[1] = from->tags[1];
  s->tags[2] = from->tags[2];
  s->tags[3] = from->tags[3];
  s->tags[4] = from->tags[4];
  s->tags[5] = from->tags[5];
  s->tags[6] = from->tags[6];
  s->tags[7] = from->tags[7];
  return s;
}
