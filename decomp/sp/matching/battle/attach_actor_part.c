#include "ak.h"

/* 002FFD00 */
void attach_actor_part(AnimNode *n, ChildCommand *q, Turn *t) {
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
    Shot *s;
    int i;
    Target *m;
    HitInfo *h;
    u32 side;
    if (n->status.flags[2])
      return;
    s = AT_INDEX(Shot, t->shots, n->tags[2]);
    i = n->tags[1];
    if (!(n->tags[4] ? i < s->hits.count : i < s->count))
      return;
    side = t->side;
    m = AT_INDEX(Target, s->hits.targets, i);
    bank -= side;
    h = m->info;
    slot = m->index;
    switch (q->group) {
    case 0:
    case 1:
    case 2:
    case 3:
    case 4:
    case 5:
      break;
    case 6: {
      u8 skip;
      switch (h->flag) {
      case 0:
        if (!m->flag)
          skip = 0;
        else if (h->variant)
          skip = 1;
        else
          skip = 0;
        break;
      default:
        skip = 1;
        break;
      }
      if (skip)
        return;
    } break;
    case 7: {
      u8 skip;
      switch (h->flag) {
      case 0:
        if (!m->flag)
          skip = 1;
        else if (h->variant)
          skip = 1;
        else
          skip = 0;
        break;
      default:
        skip = 1;
        break;
      }
      if (skip)
        return;
    } break;
    /* Once this group starts the 30-step shadow countdown, attempts
     * to attach another target animation stop at status +2. */
    case 8:
      if (m->flag)
        return;
      n->status.flags[2] = 1;
      AT_INDEX(Actor, actor_groups[n->tags[3]].actors, n->tags[0])
          ->shadow_ticks = 30;
      break;
    case 9:
      if (!h->variant)
        return;
      break;
    case 10:
      if (!h->variant || !m->flag)
        return;
      break;
    case 11:
      if (hit_class(h) != 3)
        return;
      break;
    case 12:
      if (hit_class(h) != 3)
        return;
      break;
    case 13:
      if (!has_extra(h))
        return;
      break;
    case 14:
      if (!has_extra(h))
        return;
      break;
    }
    break;
  }
  default:
    slot = n->tags[0];
    break;
  }
  replace_child(n, q, bank, slot);
}
