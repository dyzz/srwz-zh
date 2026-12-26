#include "ak.h"

/* 002EB550 */
u8 exclude_situation(SceneData *d, CueArgs *args, CueRule *r) {
  u8 fail;
  fail = 1;
  switch (r->side) {
  case 0:
    if (d->selection.id == r->value)
      fail = 0;
    break;
  case 1:
    if (d->selection.id < r->value)
      fail = 0;
    break;
  case 2:
    if (d->selection.id > r->value)
      fail = 0;
    break;
  }
  return fail != r->index;
}

/* 002EB5F0 */
u8 consider_cue(SceneData *d, CueArgs *args, CuePool *pool, CueEntry *entry,
                const CueSelection *filter) {
  u8 reject = 0;
  Bundle *b = &d->sides[args->bank].bundles[args->source];
  if (entry->special) {
    CueFilter *f = &((CueFilter *)b->d)[entry->first];
    if (filter->enabled && filter->id == f->id && filter->index == f->index) {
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
