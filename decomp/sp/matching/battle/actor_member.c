#include "ak.h"

/* 00301E10 */
s8 actor_member(Actor *a) {
  if (a->mark < 0)
    return -1;
  return *(s8 *)&marks[a->mark].id;
}
