#include "ak.h"

/* 00306230 */
void queue_split_cues(SceneLayer *s) {
  /* The selected target goes into main. Compact all other targets
   * into members, without a gap at the selected position. */
  Shot *shot;
  Turn *t;
  Actors *left, *right;
  int i;
  CueSide *first, *second;
  CueArgs args;
  t = &turns[turn_index];
  shot = AT_INDEX(Shot, t->shots, s->tags[2]);
  left = &actor_groups[t->side];
  first = &s->data.sides[0];
  second = &s->data.sides[1];
  first->team = left->team;
  first->main = left->members[shot->sources[0].member];
  right = &actor_groups[t->side ^ 1];
  second->team = right->team;
  i = 0;
  if (i < shot->hits.count) {
    int extra = 0;
    Target *hit = shot->hits.targets;
    do {
      ActorInfo *member = right->members[hit->member];
      if (i == shot->hits.skip)
        second->main = member;
      else
        second->members[extra++] = member;
      i++;
      hit++;
    } while (i < shot->hits.count);
  }
  right = &actor_groups[t->side ^ 1];
  second->previous = right->members[shot->hits.targets[0].member];
  switch ((u8)s->locked) {
  case 0:
    args.member = shot->hits.skip;
    args.side = 0;
    if (is_pair(t))
      append_cue(&s->data, &args, 1, 5, -1, 0, -1);
    else
      append_cue(&s->data, &args, 1, 4, -1, 0, -1);
    break;
  }
  if (t->swap) {
    args.side = 2;
    args.member = 0;
    append_cue(&s->data, &args, 2, 25, -1, 0, -1);
    {
      Target *hit = &shot->hits.targets[1];
      HitInfo *info = hit->info;
      int allowed;
      u8 n = info->form, m = info->mark, low = ((u8 *)&info->id)[0],
         high = ((u8 *)&info->id)[1], b = info->extra, a = info->state;
      args.side = 0;
      args.member = 0;
      args.a = a;
      args.b = b;
      args.e = high;
      args.f = low;
      args.c = m;
      args.d = n;
      allowed = hit->flag == 0 && hit->info->flag == 0;
      if (allowed)
        append_cue(&s->data, &args, 3, 10, -1, 0, -1);
    }
  } else {
    Target *hit = &shot->hits.targets[0];
    HitInfo *info = hit->info;
    int allowed;
    u8 n = info->form, m = info->mark, low = ((u8 *)&info->id)[0],
       high = ((u8 *)&info->id)[1], b = info->extra, a = info->state;
    args.a = a;
    args.b = b;
    args.e = high;
    args.f = low;
    args.c = m;
    args.d = n;
    args.side = 0;
    args.member = 0;
    allowed = hit->flag == 0 && hit->info->flag == 0;
    if (allowed)
      append_cue(&s->data, &args, 3, 10, -1, 0, -1);
  }
  s->script.current++;
}
