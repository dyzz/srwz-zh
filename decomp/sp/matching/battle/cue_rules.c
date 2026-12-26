#include "ak.h"

/* 002EFF80 */
u8 member_unit_id(CueSide *s, CueRule *r, int i) {
  ActorInfo *a = s->members[i];
  if (a == 0)
    return 1;
  else
    return cue_unit_differs(a, r);
}

/* 002EFFC0 */
u8 previous_unit_id(CueSide *s, CueRule *r) {
  ActorInfo *a = s->previous;
  if (a == 0)
    return 1;
  else
    return cue_unit_differs(a, r);
}

/* 002EFFF0 */
u8 main_unit_id(CueSide *s, CueRule *r) {
  ActorInfo *a = s->main;
  if (a == 0)
    return 1;
  else
    return cue_unit_differs(a, r);
}

/* 002F0020 */
u8 member_pilot_id(CueSide *s, CueRule *r, int i) {
  ActorInfo *a = s->members[i];
  Pilot *p;
  if (!a)
    return 1;
  p = &a->profile.pilots[0];
  if (p->face < 0)
    return 1;
  return different_pilot(p, r);
}

/* 002F0080 */
u8 previous_pilot_id(CueSide *s, CueRule *r) {
  ActorInfo *a = s->previous;
  Pilot *p;
  if (!a)
    return 1;
  p = &a->profile.pilots[0];
  if (p->face < 0)
    return 1;
  return different_pilot(p, r);
}

/* 002F00D0 */
#ifdef SRWZ_MAINLINE
u8 main_pilot_id(CueSide *s, CueRule *r, int i) {
  ActorInfo *a = s->main;
  Pilot *p;
  if (!a)
    return 1;
  p = &a->profile.pilots[i];
  if (p->face < 0)
    return 1;
  return different_pilot(p, r);
}
#else
u8 main_pilot_id(CueSide *s, CueRule *r) {
  ActorInfo *a = s->main;
  Pilot *p;
  if (!a)
    return 1;
  p = &a->profile.pilots[0];
  if (p->face < 0)
    return 1;
  return different_pilot(p, r);
}

/* 002F0120 */
u8 other_pilot_id(CueSide *s, CueRule *r) {
  int i;
  if (!s->main)
    return 1;
  for (i = 1; i < s->main->pilot_count; i++) {
    Pilot *p = &s->main->profile.pilots[i];
    if (p->face < 0)
      return 1;
    if ((u8)different_pilot(p, r) == 0)
      return 0;
  }
  return 1;
}
#endif

/* 002F01F0 */
u8 member_unit_mask(CueSide *s, CueRule *r, int i) {
  ActorInfo *a = s->members[i];
  if (a == 0)
    return 1;
  else
    return exclude_unit(a, r);
}

/* 002F0230 */
u8 previous_unit_mask(CueSide *s, CueRule *r) {
  ActorInfo *a = s->previous;
  if (a == 0)
    return 1;
  else
    return exclude_unit(a, r);
}

/* 002F0260 */
u8 main_unit_mask(CueSide *s, CueRule *r) {
  ActorInfo *a = s->main;
  if (a == 0)
    return 1;
  else
    return exclude_unit(a, r);
}

/* 002F0290 */
u8 member_pilot_mask(CueSide *s, CueRule *r, int i) {
  ActorInfo *a = s->members[i];
  Pilot *p;
  if (!a)
    return 1;
  p = &a->profile.pilots[0];
  if (p->face < 0)
    return 1;
  return exclude_pilot(p, r);
}

/* 002F02F0 */
u8 previous_pilot_mask(CueSide *s, CueRule *r) {
  ActorInfo *a = s->previous;
  Pilot *p;
  if (!a)
    return 1;
  p = &a->profile.pilots[0];
  if (p->face < 0)
    return 1;
  return exclude_pilot(p, r);
}

/* 002F0340 */
#ifdef SRWZ_MAINLINE
u8 main_pilot_mask(CueSide *s, CueRule *r, int i) {
  ActorInfo *a = s->main;
  Pilot *p;
  if (!a)
    return 1;
  p = &a->profile.pilots[i];
  if (p->face < 0)
    return 1;
  return exclude_pilot(p, r);
}
#else
u8 main_pilot_mask(CueSide *s, CueRule *r) {
  ActorInfo *a = s->main;
  Pilot *p;
  if (!a)
    return 1;
  p = &a->profile.pilots[0];
  if (p->face < 0)
    return 1;
  return exclude_pilot(p, r);
}

/* 002F0390 */
u8 other_pilot_mask(CueSide *s, CueRule *r) {
  /* Unlike the ID path, this loop rechecks the count for nonzero
   * and relies on the negative face sentinel. Keep the original test. */

  int i;
  CueSide *side;
  CueRule *rule;
  ActorInfo *a;
  side = s;
  rule = r;
  a = s->main;
  if (!a)
    return 1;
  for (i = 1; a->pilot_count; i++) {
    Pilot *p = &a->profile.pilots[i];
    if (p->face < 0)
      return 1;
    if ((u8)exclude_pilot(p, rule) == 0)
      return 0;
    a = side->main;
  }
  return 1;
}
#endif

/* 002F0440 */
u8 team_mask(CueSide *s, CueRule *r) {
  TeamInfo *team = s->team;
  if (team == 0)
    return 1;
  else
    return exclude_team(team, r);
}
