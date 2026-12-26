#include "ak.h"

/* 002EEF50 */
int update_tags(Turn *t, u8 *p) {
  u8 other = p[4];
  int n = p[1];
  Shot *s = AT_INDEX(Shot, t->shots, p[2]);
  int *id;
  if (!(other ? n < s->hits.count : n < s->count))
    return -1;
  id = other ? &AT_INDEX(Target, s->hits.targets, n)->index
             : &s->sources[n].index;
  {
    int v;
    v = *id;
    p[3] = (u8)p[4] ^ t->action->side;
    if (v >= 0)
      p[0] = (u8)v;
  }
  return *id;
}
