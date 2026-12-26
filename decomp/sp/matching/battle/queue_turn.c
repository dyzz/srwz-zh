#include "ak.h"

/* 0030A1C0 */
void queue_turn(Battle *b) {
  Turn *t;
  Timeline *line;
  int other;
  ActionInfo *act;
  Store *store;
  int i, j;
  Program *p;
  u8 *v;
  u8 state;
  int allow, mode;
  prepare_turn(b);
  line = &renderer.timeline;
  t = &line->turns[line->index];
  act = t->action;
  store = get_store();
  mode = 0;
  allow = 1;
  if (t->kind == 1)
    mode = 2;
  if (t->action->triple)
    mode = 3;
  if (mode == 3)
    allow = 0;
  configure_store(store, (s8)allow, (s8)mode);
  init_cutins(store);
  reset_sources(store);
  reset_cutins(store);
  reset_bank_index(store);
  p = &b->script;
  p->count = 0;
  p->used = 0;
  p->current = 0;
  /* Direction changes load a fresh overlay before actor setup. */
  if ((u8)(previous_side ^ front_side)) {
#ifdef SRWZ_MAINLINE
    queue_op(p, 15, 0);
    queue_op(p, 20, 0);
#else
    if (context->show_portrait) {
      queue_op(p, 15, 0);
      queue_op(p, 20, 0);
    }
#endif
    queue_op(p, 13, 0);
    queue_op(p, 14, 0);
    if (b->layers[0].info->reset)
      queue_op(p, 7, 0);
    queue_op(p, 32, 0);
    state = 0;
  } else {
    state = 1;
    if (b->layers[0].info->reset)
      queue_op(p, 8, 0);
    else
      queue_op(p, 7, 0);
    queue_op(p, 0, 0);
    queue_op(p, 1, 0);
  }
  queue_op(p, 2, 0);
  other = t->side ^ 1;
  for (i = 0; i < 2; i++) {
    Actors *side = SIDE(b, i);
    int link = other ^ i;
    for (j = 0; j < 4; j++) {
      Actor *a = &side->actors[j];
      if (a->ready) {
        v = queue_op(p, 3, 8);
        v[0] = i;
        v[1] = j;
        a->link_now = link;
      }
      a->state = state;
    }
  }
  if (t->kind == 1) {
    i = 0;
    if (i < t->count) {
      Shot *shot = t->shots;
      do {
        SceneLayer *l = LAYER(b, i);
        l->locked = shot->sources[shot->selected].info->mode;
        l->script.count = 0;
        l->script.used = 0;
        l->script.current = 0;
        queue_op(&l->script, 0, 0);
        v = queue_op(p, 12, 8);
        v[0] = i;
        i++;
        shot++;
      } while (i < t->count);
    }
    for (j = i; j < 2; j++)
      LAYER(b, j)->locked = 1;
  } else {
    SceneLayer *l = &b->layers[0];
    Shot *shot = &t->shots[0];
    l->locked = AT_INDEX(Source, shot->sources, shot->selected)->info->mode;
    l->script.count = 0;
    l->script.used = 0;
    l->script.current = 0;
    queue_op(&l->script, 0, 0);
    v = queue_op(p, 11, 8);
    v[0] = 0;
    b->layers[1].locked = 1;
  }
  if (context->show_portrait) {
    queue_op(p, 19, 0);
    queue_op(p, 20, 0);
  }
  queue_op(p, 31, 0);
  queue_op(p, 40, 0);
  queue_op(p, 9, 0);
  if ((u8)(previous_side ^ front_side)) {
    v = queue_op(p, 36, 8);
    v[0] = 1;
    v[1] = 1;
    v[2] = 1;
    v[3] = 1;
    queue_op(p, 39, 0);
    v = queue_op(p, 26, 8);
    v[0] = act->side ? -1 : 1;
    ((s8 *)v)[1] = -1;
    queue_op(p, 27, 0);
  } else {
    v = queue_op(p, 36, 8);
    v[0] = 0;
    v[1] = 0;
    v[2] = 0;
    v[3] = 0;
    queue_op(p, 39, 0);
  }
  queue_op(p, 16, 0);
  queue_op(p, 17, 0);
  if (active_scene(b)) {
    v = queue_op(p, 26, 8);
    v[0] = act->side ? -1 : 1;
    v[1] = 1;
    queue_op(p, 27, 0);
    queue_op(p, 33, 0);
    if (t->swap)
      queue_op(p, 49, 0);
    else
      queue_op(p, 41, 0);
  } else {
    if (line->turns[line->index + 1].kind == 3) {
      v = queue_op(p, 24, 8);
      v[0] = 0;
      v[1] = 128;
      v[2] = 15;
      v[3] = 1;
      queue_op(p, 25, 0);
      queue_op(p, 48, 0);
    } else {
      if (t->side != AT_INDEX(Turn, line->turns, line->index + 1)->side) {
        v = queue_op(p, 26, 8);
        v[0] = act->side ? -1 : 1;
        v[1] = 1;
        queue_op(p, 27, 0);
      }
      queue_op(p, 10, 0);
    }
  }
}
