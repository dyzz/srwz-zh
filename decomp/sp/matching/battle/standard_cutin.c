#include "ak.h"

/* 0030ACB0 */
void standard_cutin(Battle *b) {
  u8 *packet;
  Program *p;
  int i;
  AttackInfo *current;
  Profile *profile;
  SceneLayer *l;
  Turn *t;
  Shot *shot;
  u8 *v;
  AttackInfo *info;
  u16 code;
  l = LAYER(b, *params(b));
  code = l->script.op[l->script.current].code;
  switch (code) {
  case 0: {
    int active;
    playback.waiting = 1;
    p = &l->script;
    p->count = 0;
    p->used = 0;
    p->current = 0;
    t = &turns[turn_index];
    shot = AT_INDEX(Shot, t->shots, l->tags[2]);

    info = AT_INDEX(Source, shot->sources, shot->selected)->info;
    if (t->action->triple) {
      l->resource = 0;
      l->mode = 2;
      l->variant = 0;
      active = !l->locked;
      if (active) {

        queue_op(p, 3, 0);
        queue_op(p, 4, 0);
        for (i = 0; i < 3; i++) {

          v = queue_op(p, 5, 8);
          current = shot->sources[i].info;
          v[2] = i;
          *(u16 *)v = current->id;
          v = queue_op(p, 6, 8);
          v[2] = i;
          v[3] = (u8)shot->sources[i].index;
          v = queue_op(p, 22, 8);
          v[0] = 0;
          v[1] = i;
          v[2] = i;
          v = queue_op(p, 23, 8);
          v[0] = 0;
          v[1] = i;
          v[2] = i;
          packet = queue_op(p, 26, 8);
          *(u16 *)packet = current->bank;
          packet[2] = map_bank(2, i);
          queue_op(p, 27, 0);
        }
      } else {
        v = queue_op(p, 22, 8);
        v[0] = 0;
        v[1] = 0;
        v[2] = 0;
        v = queue_op(p, 23, 8);
        v[0] = 0;
        v[1] = 0;
        v[2] = 0;
      }
    } else {
      active = !l->locked;
      if (active) {
        queue_op(p, 2, 0);
        queue_op(p, 1, 0);
        l->resource = info->id;
        l->mode = 2;
        l->variant = 0;
        packet = queue_op(p, 26, 8);
        *(u16 *)packet = info->bank;
        packet[2] = map_bank(0, 0);
        queue_op(p, 27, 0);
      }
      v = queue_op(p, 22, 8);
      v[0] = 0;
      v[1] = 0;
      v[2] = 0;
      v = queue_op(p, 23, 8);
      v[0] = 0;
      v[1] = 0;
      v[2] = 0;
    }
    active = !l->locked;
    if (!active)
      queue_op(p, 24, 0);
    else {
      v = queue_op(p, 22, 8);
      v[0] = 1;
      v[1] = 0;
      v[2] = 0;
      v = queue_op(p, 23, 8);
      v[0] = 1;
      v[1] = 0;
      v[2] = 0;

      queue_op(p, 24, 0);

      profile = &SIDE(b, t->side)->members[info->member]->profile;
      if (profile->pilots[0].standard >= 0) {
        v = queue_op(p, 7, 8);
        if (profile->pilots[0].standard < 0)
          script_error(no_standard);
        v[0] = (u16)profile->pilots[0].standard;
        queue_op(p, 8, 0);
        l->missing = 0;
      } else
        l->missing = 1;
      if (shot->hits.targets[shot->hits.skip].info->extra) {
        queue_op(p, 9, 0);
        queue_op(p, 10, 0);
      }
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
