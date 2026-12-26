#include "ak.h"

/* 002EF7D0 */
u8 cue_unit_differs(ActorInfo *v, CueRule *r) { return v->id != r->value; }

/* 002EF7F0 */
u8 exclude_unit(ActorInfo *v, CueRule *r) {
  int group = r->group;
  if (!group) {
    if (((u16)v->traits.masks.values[0] >> r->value) & 1)
      return 0;
  } else {
    int subgroup = r->subgroup;
    if (!subgroup) {
      if (v->traits.group == group &&
          (((u16)v->traits.masks.values[1] >> r->value) & 1))
        return 0;
    } else if (v->traits.group == group && v->traits.subgroup == subgroup &&
               (((u16)v->traits.masks.values[2] >> r->value) & 1))
      return 0;
  }
  return 1;
}

/* 002EF8A0 */
u8 different_pilot(Pilot *v, CueRule *r) { return v->id != r->value; }

/* 002EF8C0 */
u8 exclude_pilot(Pilot *v, CueRule *r) {
  int group = r->group;
  if (!group) {
    if (((u16)v->traits.masks.values[0] >> r->value) & 1)
      return 0;
  } else {
    int subgroup = r->subgroup;
    if (!subgroup) {
      if (v->traits.group == group &&
          (((u16)v->traits.masks.values[1] >> r->value) & 1))
        return 0;
    } else if (v->traits.group == group && v->traits.subgroup == subgroup &&
               (((u16)v->traits.masks.values[2] >> r->value) & 1))
      return 0;
  }
  return 1;
}

/* 002EF970 */
u8 exclude_team(TeamInfo *v, CueRule *r) {
  int group = r->group;
  if (!group) {
    if (((u16)v->traits.masks.values[0] >> r->value) & 1)
      return 0;
  } else {
    int subgroup = r->subgroup;
    if (!subgroup) {
      if (v->traits.group == group &&
          (((u16)v->traits.masks.values[1] >> r->value) & 1))
        return 0;
    } else if (v->traits.group == group && v->traits.subgroup == subgroup &&
               (((u16)v->traits.masks.values[2] >> r->value) & 1))
      return 0;
  }
  return 1;
}

/* 002EFA20 */
u8 exclude_group(const ExtraCode *v, CueRule *r) {
  int group = r->group;
  if (!group) {
    if (((u16)v->traits.masks.values[0] >> r->value) & 1)
      return 0;
  } else {
    int subgroup = r->subgroup;
    if (!subgroup) {
      if (v->traits.group == group &&
          (((u16)v->traits.masks.values[1] >> r->value) & 1))
        return 0;
    } else if (v->traits.group == group && v->traits.subgroup == subgroup &&
               (((u16)v->traits.masks.values[2] >> r->value) & 1))
      return 0;
  }
  return 1;
}

/* 002EFAD0 */
u8 exclude_branch(const TraitBranch *v, CueRule *r) {
  int group = r->group;
  if (!group) {
    if (((u16)v->traits.masks.values[0] >> r->value) & 1)
      return 0;
  } else {
    int subgroup = r->subgroup;
    if (!subgroup) {
      if (v->traits.group == group &&
          (((u16)v->traits.masks.values[1] >> r->value) & 1))
        return 0;
    } else if (v->traits.group == group && v->traits.subgroup == subgroup &&
               (((u16)v->traits.masks.values[2] >> r->value) & 1))
      return 0;
  }
  return 1;
}
