#include "ak.h"

/* 002ECA50 */
void init_pilot_info(Pilot *p, int face) {
  p->face = face;
  p->standard = -1;
  p->data = 0;
  p->flag = 0;
}

/* 002ECA70 */
void init_member_info(ActorInfo *m) {
  int i;
  m->unit_id = 0;
  m->asset = 0;
  m->profile.max_hp = m->profile.hp = 5000;
  m->profile.max_en = m->profile.en = 200;
  init_pilot_info(&m->profile.pilots[0], 0);
  for (i = 1; i < 7; i++)
    init_pilot_info(&m->profile.pilots[i], -1);
}

/* 002ECAF0 */
void init_attack_info(AttackInfo *p) {
  p->member = 0;
  p->cost = 0;
}

/* 002ECB00 */
void init_hit_info(HitInfo *p) {
  p->member = 0;
  p->cost = 0;
}
