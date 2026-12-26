#include "ak.h"

/* 002EB810 */
int append_cue(SceneData *d, CueArgs *args, u8 role, u8 id, s8 extra, u8 source,
               s8 slot) {
  Bundle *b;
  CueList *list, *fallback;
  CueEntry *entry;
  CuePool pool;
  int i;
  CueTrack *track;
  /* The original still has the secondary class path below the
   * diagnostic. Registered callers use -1 to omit this class. */
  if (extra >= 0)
    script_error(bad_cue_class, service_source, 1713);
  args->bank = role >= 2;
  args->source = source;
  b = &d->sides[args->bank].bundles[args->source];
  if (!b->header)
    return 1;
  list = &((CueList *)b->a)[id];
  fallback = 0;
  if (extra >= 0)
    fallback = &((CueList *)b->a)[extra];
  track = &d->tracks[role];
  if (role == 1)
    args->type = (((u8 *)list)[3] >> 5) & 7;
  pool.weight = 0;
  pool.count = 0;
  for (i = 0; i < list->count; i++) {
    entry = &((CueEntry *)b->b)[list->first + i];
    if (consider_cue(d, args, &pool, entry, &d->selection) != 0)
      goto ready;
  }
  /* Fallback lists 30..37 contribute to the same weighted pool. */
  if (list->fallback < 8) {
    CueList *l = &((CueList *)b->a)[list->fallback + 30];
    for (i = 0; i < l->count; i++)
      consider_cue(d, args, &pool, &((CueEntry *)b->b)[l->first + i],
                   &d->selection);
  }
  if (fallback) {
    for (i = 0; i < fallback->count; i++)
      consider_cue(d, args, &pool, &((CueEntry *)b->b)[fallback->first + i],
                   &d->selection);
  }
  if (!(entry = choose_weighted_line(&pool)))
    return 1;
ready:
  if (slot < 0) {
    for (i = 0; i < entry->length; i++) {
      track->entries[i] = &((Dialogue *)b->e)[i + entry->start];
      track->faces[i] = register_face(d, track->entries[i], args->bank);
      track->sources[i] = source;
    }
    track->count = entry->length;
  } else {
    int pos = slot;
    if (entry->length == 1) {
      track->entries[pos] = &((Dialogue *)b->e)[entry->start];
      track->faces[pos] =
          register_member_face(d, track->entries[pos], args->bank, pos);
      track->sources[pos] = source;
    }
    track->count = 4;
  }
  return 0;
}
