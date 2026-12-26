#include "ak.h"

/* 002ECB80 */
void init_action_info(ActionInfo *a) {
  int i;
  a->side = 0;
  a->mode = 0;
  a->split = 0;
  a->triple = 0;
  a->wide = 0;
  a->paired = 0;
  /* The engine initializes four sources, three regular hits, and two split
   * pairs. */
  for (i = 0; i < 4; i++)
    init_attack_info(&a->sources[i]);
  for (i = 0; i < 3; i++)
    init_hit_info(&a->hits[i]);
  for (i = 0; i < 2; i++) {
    init_attack_info(&a->split_sources[i]);
    init_hit_info(&a->split_hits[i]);
  }
}

/* 002ECC50 */
void init_team_info(TeamInfo *t) {
  u32 i;
  t->flags = 1;
  t->background = 0;
  for (i = 0; i < 8; i++)
    init_member_info(&t->members[i]);
}

/* 002ECCB0 */
void init_battle_info(Context *c) {
  u32 i;
  for (i = 0; i < 2; i++)
    init_team_info(&c->teams[i]);
  {
    u32 i;
    for (i = 0; i < 3; i++)
      init_action_info(&c->actions[i]);
  }
  c->action_count = 2;
}
