#include "ak.h"

/* 002EFC90 */
Dialogue *current_line(CueTrack *t) {
  if (t->current >= t->count)
    return 0;
  return t->entries[t->current];
}

/* 002EFCC0 */
CueEntry *choose_weighted_line(CuePool *p) {
  unsigned r;
  int i;
  if (!p->count)
    return 0;
  r = next_random() % p->weight;
  for (i = 0; i < p->count; i++)
    if (r < p->limits[i])
      return p->entries[i];
  return 0;
}
