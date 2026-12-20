#include "ak.h"

/* 002EF610 */
void build_target(Turn *t, Values *data, int slot, int index, int *charged) {
  HitInfo *info;
  Actors *other;
  Target *p;
  other = &actor_groups[t->side ^ 1];
  info = &t->action->hits[index];
  p = AT_INDEX(Target, t->shots[0].hits.targets, slot);
  p->info = info;
  p->member = info->member;
  resolve_hit(t, p, info, other, data, charged);
}
