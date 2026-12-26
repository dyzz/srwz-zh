#include "ak.h"

/* 00300200 */
void attach_other_part(AnimNode *n, ChildCommand *q, Turn *t) {
  int bank = n->tags[5];
  s8 slot;
  switch (bank) {
  case 0: {
    Shot *s = AT_INDEX(Shot, t->shots, n->tags[2]);
    bank += t->side;
    slot = (s8)AT_INDEX(Source, s->sources, n->tags[1])->index;
    break;
  }
  case 1: {
    Shot *s = AT_INDEX(Shot, t->shots, n->tags[2]);
    bank -= t->side;
    slot = (s8)AT_INDEX(Target, s->hits.targets, n->tags[1])->index;
    break;
  }
  case 7:
    slot = n->tags[0];
    break;
  case 8:
    slot = n->tags[0];
    break;
  case 9: {
    HitInfo *h =
        AT_INDEX(Target, shot_hits(t, n->tags[2])->targets, n->tags[1])->info;
    if (hit_class(h) != 3)
      return;
    slot = n->tags[0];
    break;
  }
  case 10: {
    HitInfo *h =
        AT_INDEX(Target, shot_hits(t, n->tags[2])->targets, n->tags[1])->info;
    if (!has_extra(h))
      return;
    slot = n->tags[0];
    break;
  }
  case 4:
    if ((u8) !!(q->flags & 2)) {
      Shot *s = AT_INDEX(Shot, t->shots, n->tags[2]);
      if (!AT_INDEX(Actor, actor_groups[(u8)!n->tags[3]].actors,
                    s->hits.targets[0].index)
               ->special)
        return;
    }
    slot = n->tags[0];
    break;
  default:
    slot = n->tags[0];
    break;
  }
  replace_child(n, q, bank, slot);
}
