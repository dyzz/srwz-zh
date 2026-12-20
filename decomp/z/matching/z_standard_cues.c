#include "ak.h"

/* 002FF7B0 */
void queue_standard_cues(SceneLayer *s) {
  ActionInfo *action;
  int i;
  Shot *shot;
  Actors *left, *right;
  Turn *t;
  CueArgs args;
  /* Scene command 24. Build speaker lists for the first shot. The
   * selected source and target are separated from the other members. */
  t = &turns[turn_index];
  action = t->action;
  shot = &t->shots[0];
  if (action->triple) {
    left = &actor_groups[t->side];
    s->data.sides[0].team = left->team;
    s->data.sides[0].main = left->members[shot->sources[0].member];
    s->data.sides[0].members[0] = left->members[shot->sources[1].member];
    s->data.sides[0].members[1] = left->members[shot->sources[2].member];
  } else {
    Actors *members;
    members = &actor_groups[t->side];
    s->data.sides[0].team = members->team;
    i = 0;
    if (i < action->count) {
      Source *source = shot->sources;
      int extra = 0;
      do {
        ActorInfo *m = members->members[source->member];
        if (i == shot->selected)
          s->data.sides[0].main = m;
        else
          s->data.sides[0].members[extra++] = m;
        i++;
        source++;
      } while (i < action->count);
    }
  }
  right = &actor_groups[t->side ^ 1];
  s->data.sides[1].team = right->team;
  i = 0;
  if (i < shot->hits.count) {
    int extra = 0;
    Target *entry = shot->hits.targets;
    do {
      ActorInfo *m = right->members[entry->member];
      if (i == shot->hits.skip)
        s->data.sides[1].main = m;
      else
        s->data.sides[1].members[extra++] = m;
      i++;
      entry++;
    } while (i < shot->hits.count);
  }
  /* Previous speaker comes from slot 0 of the first eligible turn
   * on this side, even if a different source was selected. */
  {
    u32 j;
    for (j = 1; j < (u32)turn_index; j++) {
      Turn *prior = &turns[j];
      if (prior->kind != 1) {
        Actors *group = &actor_groups[prior->side];
        if (prior->action->side == action->side) {
          Shot *other = &prior->shots[0];
          s->data.sides[0].previous = group->members[other->sources[0].member];
          break;
        }
      }
    }
  }
  right = &actor_groups[t->side ^ 1];
  s->data.sides[1].previous = right->members[shot->hits.targets[0].member];
  switch ((u8)s->locked) {
  case 0: {
    Source *src = &shot->sources[shot->selected];
    if (t->action->triple) {
      args.side = 1;
      args.member = 0;
      if ((u8)append_cue(&s->data, &args, 1, 27, -1, 0, 0) == 1)
        append_cue(&s->data, &args, 1, 26, -1, 0, 0);
      if ((u8)append_cue(&s->data, &args, 1, 29, -1, 1, 1) == 1)
        append_cue(&s->data, &args, 1, 28, -1, 1, 1);
      if ((u8)append_cue(&s->data, &args, 1, 29, -1, 2, 2) == 1)
        append_cue(&s->data, &args, 1, 28, -1, 2, 2);
      append_cue(&s->data, &args, 1, src->info->variant + 38, -1, 0, 3);

    } else {
      /* Convert the byte flag to a 0/1 selector before the narrow store.
       * Keeping the byte and enum distinct preserves the conditional move. */
      {
        enum CueSideMode { SINGLE, WIDE };
        u8 wide;
        u8 side;
        int member;
        enum CueSideMode code;
        wide = action->wide;
        member = shot->hits.skip;
        side = wide ? WIDE : SINGLE;
        code = (enum CueSideMode)side;
        args.side = code;
        args.member = member;
      }
      append_cue(&s->data, &args, 1, src->info->variant + 38, -1, 0, -1);

      if (action->mode == 2) {
        args.type = 255;
        {
          int member = shot->hits.skip;
          args.side = 2;
          args.member = member;
        }
        append_cue(&s->data, &args, 0, 2, -1, 0, -1);

      } else if (action->mode == 3) {
        args.type = 255;
        {
          int member = shot->hits.skip;
          args.side = 2;
          args.member = member;
        }
        append_cue(&s->data, &args, 0, 3, -1, 0, -1);

      } else {
        {
          int member = shot->hits.skip;
          args.side = 0;
          args.member = member;
        }
        if (args.type) {
          if (args.type < 4) {
            append_cue(&s->data, &args, 0, args.type + 6, -1, 0, -1);
          } else if ((u8)append_cue(&s->data, &args, 0, action->mode, -1, 0,
                                    -1) != 0)
            append_cue(&s->data, &args, 0, 0, -1, 0, -1);
        }
      }
    }
    break;
  }
  case 1:
  case 2:
    break;
  case 4:
    args.member = shot->hits.skip;
    args.side = 0;
    if ((u8)append_cue(&s->data, &args, 0, 24, -1, 0, -1) != 0)
      append_cue(&s->data, &args, 0, 21, -1, 0, -1);
    append_cue(&s->data, &args, 1, 0, -1, 0, -1);
    break;
  case 5:
    args.member = shot->hits.skip;
    args.side = 0;
    if ((u8)append_cue(&s->data, &args, 0, 23, -1, 0, -1) != 0)
      append_cue(&s->data, &args, 0, 21, -1, 0, -1);
    append_cue(&s->data, &args, 1, 0, -1, 0, -1);
    break;
  case 6:
    args.member = shot->hits.skip;
    args.side = 0;
    if ((u8)append_cue(&s->data, &args, 0, 22, -1, 0, -1) != 0)
      append_cue(&s->data, &args, 0, 21, -1, 0, -1);
    append_cue(&s->data, &args, 1, 0, -1, 0, -1);
    break;
  default:
    args.member = shot->hits.skip;
    args.side = 0;
    append_cue(&s->data, &args, 0, 21, -1, 0, -1);
    append_cue(&s->data, &args, 1, 0, -1, 0, -1);
    break;
  }
  /* Role 2 is always requested before the final role 3 reaction. */
  args.side = 2;
  args.member = 0;
  append_cue(&s->data, &args, 2, 25, -1, 0, -1);

  {
    HitInfo *info;
    Target *hit = AT_INDEX(Target, shot->hits.targets, shot->hits.skip);
    info = hit->info;
    {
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
    }
    switch (info->flag) {
    case 0: {
      /* Z tests the 50-point threshold here. SP does it earlier in
       * target_reaction, before selecting the line. */
      int flag = hit->flag;
      if (!flag) {
        append_cue(&s->data, &args, 3, 10, -1, 0, -1);
      } else
        switch (flag) {
        case 1:
          if (info->amount > 50)
            append_cue(&s->data, &args, 3, 11, -1, 0, -1);
          else {
            u8 available = 0;
            HitInfo *data = hit->info;
            int result;
            if (data->variant && ((u8 *)&data->bank)[1] > 0)
              available = 1;
            if (available)
              result = append_cue(&s->data, &args, 3, 14, -1, 0, -1);
            else
              result = 1;
            if ((u8)result)
              append_cue(&s->data, &args, 3, 13, -1, 0, -1);
          }
          break;
        case 2: {
          u8 available = 0;
          HitInfo *data = hit->info;
          int result;
          if (data->variant && ((u8 *)&data->bank)[1] > 0)
            available = 1;
          if (available)
            result = append_cue(&s->data, &args, 3, 14, -1, 0, -1);
          else
            result = 1;
          if ((u8)result) {
            if (info->amount > 50)
              append_cue(&s->data, &args, 3, 12, -1, 0, -1);
            else
              append_cue(&s->data, &args, 3, 13, -1, 0, -1);
          }
          break;
        }
        case 3: {
          u8 available = 0;
          HitInfo *data = hit->info;
          int result;
          if (data->variant && ((u8 *)&data->bank)[1] > 0)
            available = 1;
          if (available)
            result = append_cue(&s->data, &args, 3, 14, -1, 0, -1);
          else
            result = 1;
          if ((u8)result)
            append_cue(&s->data, &args, 3, 13, -1, 0, -1);
          break;
        }
        }
      break;
    }
    case 1:
      if (info->special) {
        if ((u8)append_cue(&s->data, &args, 3, 20, -1, 0, -1) == 1)
          append_cue(&s->data, &args, 3, 15, -1, 0, -1);

      } else {
        u8 result;
        if (((u8 *)&info->id)[0])
          result = append_cue(&s->data, &args, 3, 19, -1, 0, -1);

        else if (info->extra)
          result = append_cue(&s->data, &args, 3, 18, -1, 0, -1);

        else
          result = 1;
        if (result == 1)
          append_cue(&s->data, &args, 3, 17, -1, 0, -1);
      }
      break;
    case 2: {
      int result;
      if (info->form)
        result = append_cue(&s->data, &args, 3, 16, -1, 0, -1);
      else
        result = 1;

      if ((u8)result == 1)
        append_cue(&s->data, &args, 3, 15, -1, 0, -1);

      break;
    }
    default:
      script_error(bad_hit_type, info->flag);
      append_cue(&s->data, &args, 3, 10, -1, 0, -1);
      break;
    }
  }
  s->script.current++;
}
