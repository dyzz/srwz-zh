#include "ak.h"

/* 0030D090 */
void prepare_targets(Battle *b) {
  /* The paired, sequential and standard paths use different delays.
   * Each notice is bound to the actor identified by its current mark. */
  u8 skip;
  int i;
  u32 other;
  Turn *t;
  Actors *side;
  Program *p;
  TargetPanel *panel;
  Target *h;
  t = &turns[turn_index];
  other = t->side ^ 1;
  side = SIDE(b, other);
  if (t->kind == 1) {
    if (is_pair(t)) {
      SceneLayer *s;
      skip = 0;
      i = 0;
      if (i < t->count) {
        s = b->layers;
        do {
          Shot *q = AT_INDEX(Shot, t->shots, i);
          int allowed;
          h = q->hits.targets;
          p = &s->script;
          p->count = 0;
          p->used = 0;
          p->current = 0;
          allowed = !s->locked;
          if (allowed) {
            if (i && !skip)
              queue_op(p, 14, 0);
            else
              queue_op(p, 13, 0);
            queue_op(p, 30, 0);
          } else {
            if (q->sources[0].info->mode != 2) {
              float sign;
              Actor *a;
              int busy;
              if (t->side)
                sign = 1.0f;
              else
                sign = -1.0f;
              a = &SIDE(b, (u8)other)->actors[(u8)h->index];
              busy = has_anim(a);
              if (!busy) {
                const Standby *where;
                copy_transform(&a->active, &overlay_default);
                where = &positions[1];
                a->active.local.translation.v[0] += where->x;
                a->active.local.translation.v[1] += where->y;
                a->active.local.translation.v[2] += where->z;
                a->active.local.scale.v[0] =
                    a->active.local.scale.v[0] * where->sx;
                a->active.local.scale.v[1] =
                    a->active.local.scale.v[1] * where->sx;
                a->active.local.translation.v[0] *= sign;
                a->active.local.scale.v[0] *= sign;
                a->state = 7;
              }
            }
            if (!i)
              skip = 1;
          }
          queue_op(p, 31, 0);
          s->delay = 30 * s->tags[2];
          setup_hit(s, t);
          panel = &s->targets;
          panel->count = 1;
          set_target_info(&side->members[actor_member(&side->actors[h->index])],
                          panel->items, h, 0);
          {
            int param = s->info->reset;
            int id;
            if (side->team->count == 1)
              id = 3;
            else
              id = side->team->key;
            locate_target_icon(panel, param, id);
          }
          s++;
          i++;
        } while (i < t->count);
      }
    } else {
      TargetPanel *panel;
      u8 skip;
      SceneLayer *s;
      int allowed;
      skip = 0;
      s = &b->layers[0];
      p = &s->script;
      p->count = 0;
      p->used = 0;
      p->current = 0;
      allowed = !s->locked;
      if (allowed) {
        queue_op(p, 13, 0);
        if (t->swap)
          queue_op(p, 33, 0);
        queue_op(p, 30, 0);
      } else {
        if (t->swap)
          queue_op(p, 33, 0);
        skip = 1;
      }
      queue_op(p, 31, 0);
      setup_hit(s, t);
      panel = &s->targets;
      panel->count = 1;
      {
        Shot *q = &t->shots[0];
        h = AT_INDEX(Target, q->hits.targets, q->hits.skip);
      }
      set_target_info(&side->members[actor_member(&side->actors[h->index])],
                      panel->items, h, 0);
      {
        int param = s->info->reset;
        int id;
        if (side->team->count == 1)
          id = 3;
        else
          id = side->team->key;
        locate_target_icon(panel, param, id);
      }
      if (t->count > 1) {
        Program *ops;
        SceneLayer *r;
        int enabled;
        r = &b->layers[1];
        ops = &r->script;
        ops->count = 0;
        ops->used = 0;
        ops->current = 0;
        if (skip)
          r->delay = 0;
        else
          queue_op(ops, 15, 0);
        enabled = !r->locked;
        if (enabled && !restore_hit(shot_hits(t, 0)->targets)) {
          queue_op(ops, 13, 0);
          queue_op(ops, 30, 0);
        } else if (skip) {
          queue_op(ops, 13, 0);
          queue_op(ops, 30, 0);
        }
        queue_op(ops, 31, 0);
        setup_hit(r, t);
        panel = &r->targets;
        panel->count = 1;
        {
          Shot *q = &t->shots[1];
          h = AT_INDEX(Target, q->hits.targets, q->hits.skip);
        }
        set_target_info(&side->members[actor_member(&side->actors[h->index])],
                        panel->items, h, 0);
        {
          int param = r->info->reset;
          int id;
          if (side->team->count == 1)
            id = 3;
          else
            id = side->team->key;
          locate_target_icon(panel, param, id);
        }
      }
    }
    goto done;
  }
  {
    SceneLayer *s;
    Program *p;
    s = &b->layers[0];
    p = &s->script;
    p->count = 0;
    p->used = 0;
    p->current = 0;
    queue_op(p, 13, 0);
    if (t->swap)
      queue_op(p, 33, 0);
    queue_op(p, 30, 0);
    queue_op(p, 31, 0);
    setup_hit(s, t);
    {
      TargetPanel *panel;
      panel = &s->targets;
      if (t->action->triple || t->action->paired)
        panel->count = t->shots[0].hits.count;
      else
        panel->count = 1;
      {
        Shot *q = &t->shots[0];
        h = AT_INDEX(Target, q->hits.targets, q->hits.skip);
      }
      set_target_info(&side->members[actor_member(&side->actors[h->index])],
                      panel->items, h, 0);
      {
        int param = s->info->reset;
        int id;
        if (side->team->count == 1)
          id = 3;
        else
          id = side->team->key;
        locate_target_icon(panel, param, id);
      }
      {
        int i;
        Shot *q; /* The first test sets up the shot base after the common
                  * return. The backedge goes to the count reload, bypassing
                  * this setup. */
        i = 1;
        goto begin_members;
      next_member:
        setup_hit_member(s, t, i);
        h = AT_INDEX(Target, q->hits.targets, i);
        set_target_info(&side->members[actor_member(&side->actors[h->index])],
                        panel->items, h, i);
        i++;
      more_members:
        if (i < (u32)panel->count)
          goto next_member;
      done:
        b->script.current++;
        return;
      begin_members:
        if (i < (u32)panel->count) {
          q = t->shots;
          goto more_members;
        }
        goto done;
      }
    }
  }
}
