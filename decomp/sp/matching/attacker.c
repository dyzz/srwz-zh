#include "menu.h"
extern int toggle_member(void *, s8, s8, s8),
    toggle_support(void *, s8, s8, s8), toggle_extra(void *, s8, s8, s8);
extern int compare_memory(const void *, const void *, int);
static inline int member_active(Team *t, int i) {
  u8 ok;
  if (t->member_status == 1 || t->member_status == 2)
    ok = 1;
  else
    ok = 0;
  return (ok == 1 && t->available[i].selected == 1);
}
static inline int support_active(Team *t, int i) {
  return t->support_status[i] == 1 && t->active.support == i + 1;
}
static inline int extra_active(Team *t, int i) {
  return t->extra_status[i] == 1 && t->active.extra == i + 1;
}
static inline int last_active(Team *t) {
  return t->last_status == 1 && t->active.last == 1;
}

/* 00412580 */
int toggle_side_actions(void *ptr, s8 side) {
  Team *team = &((Settings *)ptr)->team[side];
  Snapshot prev = ((Settings *)ptr)->choices;
  if (team->attack_side) {
    if (member_active(team, 0) || member_active(team, 1) ||
        support_active(team, 0) || support_active(team, 1)) {
      toggle_member(ptr, side, 0, 0);
      toggle_member(ptr, side, 1, 0);
      toggle_support(ptr, side, 0, 0);
      toggle_support(ptr, side, 1, 0);
    } else {
      toggle_member(ptr, side, 0, 1);
      toggle_member(ptr, side, 1, 1);
      toggle_support(ptr, side, 0, 1);
      if (!(u8)support_active(team, 0))
        toggle_support(ptr, side, 1, 1);
    }
  } else {
    if (extra_active(team, 0) || extra_active(team, 1) || last_active(team)) {
      toggle_extra(ptr, side, 0, 0);
      toggle_extra(ptr, side, 1, 0);
      toggle_extra(ptr, side, 2, 0);
    } else {
      toggle_extra(ptr, side, 0, 1);
      if (!(u8)last_active(team)) {
        toggle_extra(ptr, side, 1, 1);
        if (!(u8)extra_active(team, 0))
          toggle_extra(ptr, side, 2, 1);
      }
    }
  }
  return compare_memory(&prev, ptr, 158) != 0;
}
