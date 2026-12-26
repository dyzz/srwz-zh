#include "ak.h"

/* 0030C620 */
void queue_followup(Battle *b) {
  Timeline *q = &renderer.timeline;
  Turn *t = &q->turns[q->index];
  int i;
  Program *p;
  SceneLayer *l;
  s8 *v;
  select_direction(&renderer, 1);
  for (i = 0; i < t->count; i++) {
    SceneLayer *s = LAYER(b, i);
    s->script.count = 0;
    s->script.used = 0;
    s->script.current = 0;
    queue_op(&s->script, 11, 0);
    queue_op(&s->script, 0, 0);
  }
  p = &b->script;
  p->count = 0;
  p->used = 0;
  p->current = 0;
  queue_op(p, 13, 0);
  queue_op(p, 14, 0);
  queue_op(p, 29, 0);
  l = &b->layers[0];
  if (l->info->reset)
    queue_op(p, 7, 0);
  v = (s8 *)queue_op(p, 26, 8);
  v[0] = t->side ? 1 : -1;
  v[1] = -1;
  queue_op(p, 28, 0);
  queue_op(p, 27, 0);
  v = (s8 *)queue_op(p, 30, 8);
  v[0] = 0;
  v[1] = 1;
  v[2] = 0;
  v[3] = 1;
  v[4] = 1;
  v[5] = 1;
  v = (s8 *)queue_op(p, 38, 8);
  v[3] = 1;
  v[4] = 1;
  v = (s8 *)queue_op(p, 30, 8);
  v[0] = 1;
  v[1] = 1;
  v[2] = 0;
  v[3] = 1;
  v[4] = 0;
  v[5] = 0;
  v = (s8 *)queue_op(p, 38, 8);
  v[3] = 1;
  v[4] = 0;
  queue_op(p, 18, 0);
  if (!l->omit && t->kind != 1) {
    v = (s8 *)queue_op(p, 24, 8);
    v[0] = 0;
    ((u8 *)v)[1] = 128;
    v[2] = 5;
    v[3] = 0;
    queue_op(p, 25, 0);
  }
  queue_op(p, 41, 0);
}
