#include "ak.h"

/* 002EED30 */
void source_cost(Source *p, Values *side) {
  Status *m = &side->members[p->member];
  p->values[0] = m->hp;
  p->values[1] = p->values[0];
  if (p->values[1] < 0)
    p->values[1] = 0;
  p->values[2] = m->en;
  p->values[3] = p->values[2] - p->info->cost;
  if (p->values[3] < 0)
    p->values[3] = 0;
  m->en = p->values[3];
}

/* 002EEDA0 */
void target_cost(Target *p, Values *side, int charge) {
  Status *m = &side->members[p->member];
  p->values[0] = m->hp;
  p->values[1] = p->values[0] - p->info->amount;
  if (p->values[1] < 0)
    p->values[1] = 0;
  m->hp = p->values[1];
  p->values[2] = m->en;
  p->values[3] = p->values[2] - p->info->cost - (u8)p->info->bank -
                 p->info->expense - charge;
  if (p->values[3] < 0)
    p->values[3] = 0;
  m->en = p->values[3];
}

/* 002EEE30 */
void target_reaction(Target *p, ActorInfo *actor, int bank) {
  if (p->values[1] == 0)
    p->flag = 0;
  else {
    u32 id = p->member;
    Actors *group = &actor_groups[bank];
#ifndef SRWZ_MAINLINE
    HitInfo *h = p->info;
#endif
    ActorInfo *m = group->members[id];
    float ratio = (float)p->values[1] / m->profile.max_hp;
#ifdef SRWZ_MAINLINE
    if (ratio < 0.25f)
      p->flag = 1;
    else if (ratio < 0.75f)
      p->flag = 2;
    else
      p->flag = 3;
#else
    if (ratio < 0.25f) {
      if (h->amount > 50)
        p->flag = 1;
      else
        p->flag = 3;
    } else if (ratio < 0.75f) {
      if (h->amount > 50)
        p->flag = 2;
      else
        p->flag = 3;
    } else
      p->flag = 3;
#endif
  }
}
