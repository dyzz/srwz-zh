#include "ak.h"

/* 002EEFF0 */
u8 build_split(Turn *t, Values *data, int second, int *charged) {
  u8 destroyed = 0;
  int i;
  Actors *other;
  t->side = t->action->side;
  t->count = t->action->layers;
  other = &actor_groups[t->side ^ 1];
  for (i = 0; i < t->action->layers; i++) {
    Shot *q = AT_INDEX(Shot, t->shots, i);
    AttackInfo *src;
    set_source_group(q, 1, 0);
    src = &t->action->split_sources[i];
    q->sources[0].info = src;
    q->sources[0].member = src->member;
    source_cost(&q->sources[0], &data[t->side]);
    if (second) {
      /* The selected target uses the regular member number but
       * the hit data for this split. Both slots point to that hit. */
      Target *p;
      HitInfo *info, *first;
      set_target_group(q, 2, 1);
      info = &t->action->split_hits[i];
      first = &t->action->hits[second];
      p = AT_INDEX(Target, q->hits.targets, second);
      p->info = info;
      q->hits.targets[0].info = info;
      p->member = first->member;
      q->hits.targets[0].member = info->member;
      resolve_hit(t, p, info, other, data, charged);
      if (!p->flag)
        destroyed = 1;
    } else {
      Target *p;
      HitInfo *info;
      set_target_group(q, 1, 0);
      p = &q->hits.targets[0];
      info = &t->action->split_hits[i];
      p->info = info;
      p->member = info->member;
      resolve_hit(t, p, info, other, data, charged);
      if (!p->flag)
        destroyed = 1;
    }
  }
  return destroyed;
}
