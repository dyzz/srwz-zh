#include "ak.h"

/* 002EF3B0 */
void build_targets(Turn *t, Values *data, int *charged) {
  HitInfo *info;
  int i;
  Actors *other;
  Target *p;
  Hits *hits;
  hits = &t->shots[0].hits;
  other = &actor_groups[t->side ^ 1];
  p = hits->targets;
  info = &t->action->hits[0];
  p->info = info;
  p->member = info->member;
  resolve_hit(t, p, info, other, data, charged);
  i = 1;
  if (i < hits->count) {
    int offset;
    Target *q;
    HitInfo *extra;
    q = hits->targets + 1;
    offset = sizeof(HitInfo);
    do {
      extra =
          (HitInfo *)((u8 *)t->action + offset + sizeof(t->action->sources));
      q->info = extra;
      q->member = extra->member;
      resolve_hit(t, q, extra, other, data, charged);
      i++;
      offset += sizeof(HitInfo);
      q++;
    } while (i < t->shots[0].hits.count);
  }
}
