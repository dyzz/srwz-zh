#include "ak.h"

/* 00305580 */
void request_bundle(SceneLayer *s) {
  u8 *p = scene_args(s);
  Turn *t = &turns[turn_index];
  Shot *shot = AT_INDEX(Shot, t->shots, s->tags[2]);
  int n;
  struct FileIndex *f;
  Actors *a, *side;
  int head, len, idx;
  DataRef *d;
  if (p[0])
    n = shot->hits.targets[shot->hits.skip].member;
  else if (t->action->triple)
    n = AT_INDEX(Source, shot->sources, p[2])->member;
  else
    n = AT_INDEX(Source, shot->sources, shot->selected)->member;
  side = &actor_groups[t->side ^ p[0]];
  a = &actor_groups[(u8)p[0]];
  d = (DataRef *)a->resources[p[1]];
  f = &context->bundles;
  idx = (s16)side->members[n]->profile.pilots[0].id;
  {
    int *row = f->offsets + idx;
    head = row[0];
    len = row[1] - head;
  }
  request_data(f->id, head, len, d, 0);
  playback.waiting = 1;
  s->script.current++;
}

/* 003056E0 */
void await_bundle(SceneLayer *s) {
  u8 *p = scene_args(s);
  Actors *a = &actor_groups[p[0]];
  DataRef *d = (DataRef *)a->resources[p[1]];
  if (loading())
    return;
  d->base = (u8 *)d->first;
  parse_bundle(
#ifdef SRWZ_MAINLINE
      &s->data.sides[p[0]].bundles[p[2]],
#else
      AT_INDEX(Bundle, AT_INDEX(CueSide, s->data.sides, p[0])->bundles, p[2]),
#endif
      (BundleData *)d->base);
  playback.waiting = 0;
  s->script.current++;
}
