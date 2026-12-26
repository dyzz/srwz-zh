#include "ak.h"

/* 0030E190 */
Battle *start_battle(Battle *b, void *parent, Transform *owner, int mode) {
  Store *store = get_store();
  int i;
  Program *p;
  Turn *t;
  Actors *side;
  u8 *v;
  allocate_store(store);
  init_sources(store);
  b->owner = owner;
  b->type = 1;
  /* At startup each actor references itself and the first view.
   * Scene-relative transforms follow at Renderer +0xd1540. */
  for (i = 0; i < 2; i++) {
    int j;
    Actors *team;
    Actor *a;
    LayerInfo *scene;
    team = SIDE(b, i);
    for (j = 0; j < 4; j++) {
      a = &team->actors[j];
      scene = &renderer.scenes[0];
      reset_transform(&a->transform);
      bind_scene(a, scene, 0);
      a->live = 0;
      copy_tags(a->tags, b->tags);
      a->tags[1] = 0;
      a->tags[4] = 0;
      a->tags[2] = 0;
      a->tags[3] = 0;
      a->tags[0] = 0;
      a->tags[6] = 0;
      a->state = 0;
      a->type = 0;
      a->live = 0;
      a->tags[3] = i;
      if (j >= 0)
        a->tags[0] = j;
      init_actor(a, (Parent *)a, &a->transform, a);
    }
  }
  {
    Hud *h = &b->hud;
    Background *bg;
    reset_transform(&h->transform);
    h->live = 0;
    copy_tags(h->tags, b->tags);
    bg = &b->background;
    reset_transform(&bg->transform);
    bg->live = 0;
    copy_tags(bg->tags, b->tags);
    init_battle_background(bg, b, &b->transform, 0);
  }
  for (i = 0; i < 2; i++)
    reset_transform(&renderer.scenes[i].pose[0]);
  for (i = 0; i < 2; i++) {
    SceneLayer *s = LAYER(b, i);
    s->live = 0;
    copy_tags(s->tags, b->tags);
    s->tags[2] = i;
    init_scene(s, &renderer.scenes[i], 0);
    construct_layer(s, b, &b->transform, 0);
  }
  {
    Mist *mist = &b->overlay;
    Node *n;
    reset_transform(&mist->transform);
    mist->live = 0;
    copy_tags(mist->tags, b->tags);
    n = &b->fade;
    reset_transform(&n->transform);
    n->live = 0;
    copy_tags(n->tags, b->tags);
  }
  /* Load, position and fade in before queue_turn takes over. */
  p = &b->script;
  p->count = 0;
  p->used = 0;
  p->current = 0;
  queue_op(p, 23, 0);
  queue_op(p, 5, 0);
  queue_op(p, 6, 0);
  t = &turns[turn_index];
  b->layerCount = 1;
  b->layers[0].hidden = 0;
  b->layers[1].hidden = 1;
  side = SIDE(b, context->side);
  for (i = 0; i < side->team->count; i++) {
    acquire_index(&b->layers[0], t, i);
    v = queue_op(p, 3, 8);
    v[0] = context->side;
    v[1] = i;
    side->actors[i].link_now = 1;
  }
#ifdef SRWZ_MAINLINE
  queue_op(p, 34, 0);
#else
  if (!context->alternate)
    queue_op(p, 34, 0);
#endif
  queue_op(p, 35, 0);
  queue_op(p, 39, 0);
  queue_op(p, 13, 0);
  queue_op(p, 14, 0);
  if (context->show_portrait) {
    queue_op(p, 15, 0);
    queue_op(p, 20, 0);
  }
  if (turn_side(&active_battle, 0)->team->count > 1)
    queue_op(p, 21, 0);
  v = queue_op(p, 24, 8);
  v[0] = 128;
  v[1] = 0;
  v[2] = 15;
  v[3] = 0;
  queue_op(p, 25, 0);
  if (context->side != context->actions[0].side) {
    first_reversal = 1;
    queue_op(p, 22, 0);
    v = queue_op(p, 26, 8);
    v[0] = t->side ? -1 : 1;
    v[1] = 1;
    queue_op(p, 27, 0);
  }
  queue_op(p, 10, 0);
  return b;
}
