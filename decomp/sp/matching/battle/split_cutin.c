#include "ak.h"

/* 0030B160 */
void split_cutin(Battle *b) {
  AttackInfo *info;
  Program *p;
  u8 *v;
  u8 *key;
  Profile *profile;
  SceneLayer *l;
  u16 code;
  l = LAYER(b, *params(b));
  code = l->script.op[l->script.current].code;
  switch (code) {
  case 0: {
    Turn *t;
    Shot *shot;
    int active;
    playback.waiting = 1;
    p = &l->script;
    p->count = 0;
    p->used = 0;
    p->current = 0;
    t = &turns[turn_index];
    shot = AT_INDEX(Shot, t->shots, l->tags[2]);

    info = shot->sources[0].info;
    l->resource = info->id;
    l->mode = 2;
    l->variant = 0;
    active = !l->locked;
    if (active) {
      queue_op(p, 2, 0);
      queue_op(p, 1, 0);
      v = queue_op(p, 26, 8);
      *(u16 *)v = info->bank;
      v[2] = map_bank(1, l->tags[2]);
      queue_op(p, 27, 0);
      v = queue_op(p, 22, 8);
      v[0] = 0;
      v[1] = l->tags[2];
      v[2] = 0;
      v = queue_op(p, 23, 8);
      v[0] = 0;
      v[1] = l->tags[2];
      v[2] = 0;
      v = queue_op(p, 22, 8);
      v[0] = 1;
      v[1] = l->tags[2];
      v[2] = 0;
      v = queue_op(p, 23, 8);
      v[0] = 1;
      v[1] = l->tags[2];
      v[2] = 0;
      queue_op(p, 25, 0);
    }
    profile = &SIDE(b, t->side)->members[info->member]->profile;
    if (profile->pilots[0].split >= 0) {
      key = queue_op(p, 18, 8);
      if (profile->pilots[0].split < 0)
        script_error(no_split);
      key[0] = (u16)profile->pilots[0].split;
      queue_op(p, 19, 0);
      l->missing = 0;
    } else
      l->missing = 1;
    if (shot->hits.targets[shot->hits.skip].info->extra) {
      queue_op(p, 9, 0);
      queue_op(p, 10, 0);
    }
    queue_op(p, 15, 0);
    l->tags[4] = 0;
    l->tags[1] = 0;
    update_tags(t, l->tags);
    break;
  }
  case 15:
    playback.waiting = 0;
    b->script.current++;
    break;
  }
}
