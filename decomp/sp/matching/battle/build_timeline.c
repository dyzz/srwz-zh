#include "ak.h"

/* 0030D8F0 */
void build_timeline(Battle *b) {
  int charged;
  Values stats[2];
  u8 paired, down;
  int i, j;
  Timeline *line;
  Turn *t;
  ActionInfo *action;
  Shot *q;
  clear_node_tags(b->tags, &b->state, &b->type);
  b->live = 0;
  {
    int i;
    int j;
    Values *values;
    int k;
    Actor *a;
    Actors *team;
    for (i = 0; i < 2; i++) {
      team = SIDE(b, i);
      team->team = &context->teams[i];
      for (j = 0; j < 3; j++)
        init_data(team->resources[j]);
#ifndef SRWZ_MAINLINE
      if (context->force_color)
        team->team->color = 16;
#endif
      values = &stats[i];
      for (j = 0; j < 8; j++) {
        ActorInfo *m = &team->team->members[j];
        Status *v = &values->members[j];
        team->members[j] = m;
        v->hp = m->profile.hp;
        v->en = m->profile.en;
        v->other = m->other;
      }
      {
        for (k = 0; k < 4; k++) {
          a = &team->actors[k];
          init_data(a->payload);
          a->slot = -1;
          a->guest = 0;
          a->ready = 0;
          a->mark = -1;
        }
      }
    }
  }
  /* Opening snapshot. The ordinary turn builder will start at index 1. */
  line = &renderer.timeline;
  line->index = 0;
  line->size = 1;
  t = &line->turns[0];
  {
    int side = context->side;
    t->action = 0;
    t->side = side;
  }
  t->swap = 0;
  t->count = 1;
  q = &t->shots[0];
  {
    Values *ally = &stats[t->side];
    set_source_group(q, 4, 0);
    for (j = 0; j < q->count; j++) {
      Source *p = &q->sources[j];
      Status *m = AT_INDEX(Status, ally->members, j);
      p->info = 0;
      p->values[0] = p->values[1] = m->hp;
      p->values[2] = p->values[3] = m->en;
    }
  }
  {
    Values *opponent = &stats[(u8)!t->side];
    Target *targets = q->hits.targets;
    set_target_group(q, 3, 0);
    for (j = 0; j < q->hits.count; j++) {
      Target *p = &targets[j];
      Status *m = AT_INDEX(Status, opponent->members, j);
      p->info = 0;
      p->values[0] = p->values[1] = m->hp;
      p->values[2] = p->values[3] = m->en;
    }
  }
  /* One input action can emit a split turn before its standard turn.
   * The temporary status and single-use charge carry across both. */
  i = 0;
  if (i < context->action_count) {
    u32 off = 0;
    do {
      action =
          (ActionInfo *)((u8 *)context + off + AK_OFFSET(Context, actions));
      paired = 0;
      down = 0;
      charged = action->charged_member;
      if (action->split) {
        Actors *team;
        int key;
        t = new_turn(line, 1);
        team = SIDE(b, action->side);
        if (team->team->count == 1)
          key = 3;
        else
          key = team->team->key;
        switch (key) {
        case 2:
          t->action = action;
          t->side = t->action->side;
          t->swap = 0;
          build_split(t, stats, 0, &charged);
          break;
        default:
          t->action = action;
          t->side = t->action->side;
          t->swap = 0;
          for (j = 0; j < action->layers; j++)
            if (!action->split_sources[j].mode) {
              paired = 1;
              break;
            }
          if ((u8)(t->action->skip != 0) && paired == 1) {
            t->swap = 1;
            down = build_split(t, stats, 1, &charged);
          } else
            down = build_split(t, stats, 0, &charged);
        }
      }
      {
        Shot *q;
        AttackInfo *src;
        Source *p;
        int j;
        t = new_turn(line, 2);
        t->action = action;
        t->side = t->action->side;
        t->swap = 0;
        t->count = 1;
        q = &t->shots[0];
        set_source_group(q, action->count, action->selected);
        j = 0;
        if (j < q->count) {
          src = &action->sources[j];
          p = &q->sources[j];
          do {
            p->info = src;
            p->member = src->member;
            source_cost(p, &stats[t->side]);
            j++;
            src++;
            p++;
          } while (j < q->count);
        }
        if (t->action->paired || t->action->triple) {
          set_target_group(q, action->targets, action->skip);
          build_targets(t, stats, &charged);
        } else if ((u8)(t->action->skip != 0)) {
          if (paired) {
            set_target_group(q, 1, 0);
            /* In the second call, a3 still holds the 1 set at 0x30df30. */
            if (down)
              build_target(t, stats, 0, 0, &charged);
            else
              build_target(t, stats, 0, 1, &charged);
          } else {
            t->swap = 1;
            set_target_group(q, 2, action->skip);
            build_target(t, stats, 0, 0, &charged);
            build_target(t, stats, 1, 1, &charged);
          }
        } else {
          set_target_group(q, 1, action->skip);
          build_target(t, stats, 0, 0, &charged);
        }
      }
      i++;
      off += sizeof(ActionInfo);
    } while (i < context->action_count);
  }
  /* The terminator is included in size. */
  line->turns[line->size].kind = 3;
  line->size++;
  setup_hud(&b->hud, 11);
  {
    u8 mode = context->sequence_mode;
    reset_sequence_state();
    b->sequence = 0;
    b->sequence_mode = mode;
  }
  clear_node_tags(b->hud.tags, &b->hud.state, &b->hud.type);
  b->hud.live = 0;
  reset_background(&b->background);
  clear_node_tags(b->fade.tags, &b->fade.state, &b->fade.type);
  b->fade.live = 0;
  clear_node_tags(b->overlay.tags, &b->overlay.state, &b->overlay.type);
  b->overlay.live = 0;
  for (i = 0; i < 2; i++)
    init_scene_data(LAYER(b, i));
#ifndef SRWZ_MAINLINE
  cue_params(context->cue_a != 0, context->cue_b, context->extra,
             context->cue_d);
#endif
}
