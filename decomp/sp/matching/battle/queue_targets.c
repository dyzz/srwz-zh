#include "ak.h"

/* 0030C890 */
void queue_targets(Battle *b) {
  SceneLayer *r;
  Timeline *line;
  Turn *t;
  Program *p;
  SceneLayer *l;
  int i;
  Actors *other;
  u8 *v;
  Turn *next;
  line = &renderer.timeline;
  t = &line->turns[line->index];
  select_direction(&renderer, 1);
  for (i = 0; i < t->count; i++) {
    SceneLayer *s = LAYER(b, i);
    s->script.count = 0;
    s->script.used = 0;
    s->script.current = 0;
    queue_op(&s->script, 11, 0);
    queue_op(&s->script, 0, 0);
  }
  l = &b->layers[0];
  r = &b->layers[1];
  if (t->kind == 1) {
    if (is_pair(t) && b->layerCount > 1) {
      init_scene(l, scene_a, 2);
      init_scene(r, scene_b, 3);
      l->hidden = 0;
      r->hidden = 0;
      b->hud.lower.hidden = 1;
      b->hud.upper.hidden = 1;
    } else {
      int allowed;
      init_scene(&b->layers[0], scene_a, 1);
      init_scene(r, scene_a, 1);
      allowed = !b->layers[0].locked;
      if (allowed) {
        b->layers[0].hidden = 0;
        r->hidden = 1;
      } else {
        b->layers[0].hidden = 1;
        r->hidden = 0;
      }
      b->hud.lower.hidden = 0;
      b->hud.upper.hidden = 0;
    }
  } else {
    init_scene(l, scene_a, 0);
    init_scene(r, scene_b, 4);
    b->hud.lower.hidden = 0;
    b->hud.upper.hidden = 1;
  }
  other = SIDE(b, t->side ^ 1);
  p = &b->script;
  p->count = 0;
  p->used = 0;
  p->current = 0;
  if (t->swap) {
    Target *a = t->shots[0].hits.targets;
    Actor *x = &other->actors[a[0].index], *y = &other->actors[a[1].index];
    s8 tmp = x->slot;
    x->slot = y->slot;
    y->slot = tmp;
    /* Slot values swap. The two descriptor copies are sequential. */
    copy_target(&a[0], &a[1]);
    copy_target(&a[1], &a[0]);
    if (t->count > 1) {
      Target *z = t->shots[1].hits.targets;
      copy_target(&z[0], &z[1]);
      copy_target(&z[1], &z[0]);
    }
    if (!l->omit)
      clear_cache(&cache_a);
  } else {
    queue_op(p, 13, 0);
    queue_op(p, 14, 0);
    v = queue_op(p, 26, 8);
    v[0] = t->side ? 1 : -1;
    ((s8 *)v)[1] = -1;
  }
  queue_op(p, 42, 0);
  if (t->kind == 1) {
    if (is_pair(t))
      queue_op(p, 43, 0);
    else {
      Shot *q;
      i = 0;
      if (i < t->count) {
        q = t->shots;
        do {
          SceneLayer *s = LAYER(b, i);
          Target *hit;
          int allowed = !s->locked;
          if (allowed) {
            if (i && !s->omit) {
              v = queue_op(p, 24, 8);
              v[0] = 128;
              v[1] = 0;
              v[2] = 5;
              v[3] = 0;
            }
            v = queue_op(p, 44, 8);
            v[0] = i;
            v = queue_op(p, 45, 8);
            v[0] = i;
          }
          hit = q->hits.targets;
          {
            int done = hit->flag == 0 && hit->info->flag == 0;
            if (done)
              break;
          }
          i++;
          q++;
        } while (i < t->count);
      }
    }
  } else {
    if (!l->omit && t->swap) {
      v = queue_op(p, 24, 8);
      v[0] = 128;
      v[1] = 0;
      v[2] = 5;
      v[3] = 0;
    }
    v = queue_op(p, 46, 8);
    v[0] = 0;
  }
  queue_op(p, 47, 0);
  next = &line->turns[line->index + 1];
  if (next->kind == 3 ||
      (next->kind == 2 && next->action->sources[0].mode == 2)) {
    v = queue_op(p, 24, 8);
    v[0] = 0;
    v[1] = 128;
    v[2] = 15;
    v[3] = 1;
    queue_op(p, 25, 0);
    queue_op(p, 48, 0);
  } else {
    u32 direction = next->side;
    if ((u8)!t->side != direction) {
      v = queue_op(p, 26, 8);
      v[0] = direction ? 1 : -1;
      v[1] = 1;
      queue_op(p, 27, 0);
    }
    queue_op(p, 10, 0);
  }
}
