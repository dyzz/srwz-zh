#include "menu.h"

/* 00412180 */
int toggle_support(void *ptr, s8 side, s8 index, s8 state) {
  SideCopy *p = side_choices(ptr, side);
  if (index == 0) {
    if (!((Team *)&((Settings *)ptr)->team)[side].support_status[0]) {
      sound(6);
      return 0;
    }
    if (state == -1) {
      if (p->support == 1)
        p->support = 0;
      else
        p->support = 1;
    } else
      p->support = state;
  } else {
    if (!((Team *)&((Settings *)ptr)->team)[side].support_status[1]) {
      sound(6);
      return 0;
    }
    if (state == -1) {
      if (p->support == 2)
        p->support = 0;
      else
        p->support = 2;
    } else
      p->support = state == 0 ? 0 : 2;
  }
  sound(5);
  rebuild_teams(ptr);
  return 1;
}

/* 00412370 */
int toggle_extra(void *ptr, s8 side, s8 index, s8 state) {
  SideCopy *p = side_choices(ptr, side);
  if (index == 0) {
    if (!((Team *)&((Settings *)ptr)->team)[side].last_status) {
      sound(6);
      return 0;
    }
    if (state == -1)
      p->last ^= 1;
    else
      p->last = state;
  } else {
    if (!((Team *)&((Settings *)ptr)->team)[side].extra_status[index - 1]) {
      sound(6);
      return 0;
    }
    if (state == -1) {
      if (p->extra == index)
        p->extra = 0;
      else
        p->extra = index;
    } else
      p->extra = state == 0 ? 0 : index;
  }
  sound(5);
  rebuild_teams(ptr);
  return 1;
}
