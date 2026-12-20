#include "menu.h"
extern int populated(Entry *);

/* 00411F90 */
int toggle_member(void *ptr, s8 side, s8 index, s8 state) {
  SideCopy *p = side_choices(ptr, side);
  Team *team = &((Settings *)ptr)->team[side];
  if (!(u8)populated(&team->member[index + 1])) {
    sound(6);
    return 0;
  }
  if ((s8)(team->available[index].a + team->available[index].b)) {
    sound(6);
    return 0;
  }
  if (state == -1) {
    if (index == 0)
      p->first ^= 1;
    else
      p->second ^= 1;
  } else {
    if (index == 0)
      p->first = state;
    else
      p->second = state;
  }
  rebuild_teams(ptr);
  sound(5);
  return 1;
}
