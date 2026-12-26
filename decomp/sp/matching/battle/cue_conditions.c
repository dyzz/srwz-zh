#include "ak.h"

/* 002F1250 */
u8 exclude_situation(SceneData *d, CueArgs *args, CueRule *r) {
  u8 fail;
  switch (cue_d) {
  case 0:
    if (r->code == 0)
      return 1;
    break;
  case 1:
    if (r->code == 1)
      return 1;
    break;
  case 2:
    return 0;
  }
  fail = 1;
  switch (r->side) {
  case 0:
    if (cue_b == r->value)
      fail = 0;
    break;
  case 1:
    if (cue_b < r->value)
      fail = 0;
    break;
  case 2:
    if (cue_b > r->value)
      fail = 0;
    break;
  }
  return fail != r->index;
}

/* 002F1350 */
u8 consider_cue(SceneData *d, CueArgs *args, CuePool *pool, CueEntry *entry) {
  u8 reject = 0;
  Bundle *b = &d->sides[args->bank].bundles[args->source];
  if (entry->special) {
    CueFilter *f = &((CueFilter *)b->d)[entry->first];
    if (cue_a && cue_b == f->id && cue_c == f->index && f->flag == 1) {
      pool->entries[pool->count] = entry;
      pool->weight += entry->weight;
      pool->limits[pool->count] = pool->weight;
      pool->count++;
      return 1;
    }
    return 0;
  } else {
    int i;
    CueRule *p = &((CueRule *)b->c)[entry->first];
    for (i = 0; i < entry->count; i++, p++) {
      switch (p->type) {
      case 0:
        reject = exclude_speaker(d, args, p);
        break;
      case 1:
        reject = exclude_context(d, args, p);
        break;
      case 2:
        reject = exclude_situation(d, args, p);
        break;
      }
      if (reject)
        return 0;
    }
    pool->entries[pool->count] = entry;
    pool->weight += entry->weight;
    pool->limits[pool->count] = pool->weight;
    pool->count++;
  }
  return 0;
}
