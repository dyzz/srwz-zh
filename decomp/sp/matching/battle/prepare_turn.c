#include "ak.h"

/* 00309610 */
void prepare_turn(Battle *b) {
  Turn *t;
  /* Switch turns only after dropping the outgoing turn resources. */
  portraits.count = 0;
  if (turns[turn_index].kind) {
    Actors *side = &b->sides[0];
    int i;
    for (i = 0; i < 3; i++)
      reset_data(side->resources[i]);
    side = &b->sides[1];
    for (i = 0; i < 3; i++)
      reset_data(side->resources[i]);
    release_bank(&renderer, 10);
    release_bank(&renderer, 7);
  }
  turn_index++;
  previous_side = front_side;
  select_direction(&renderer, 0);
  t = &turns[turn_index];
  {
    int i;
    for (i = 0; i < 2; i++) {
      int j;
      Actors *side = SIDE(b, i);
      for (j = 0; j < 4; j++) {
        Actor *a = &side->actors[j];
        clear_shake(a);
        a->slot = -1;
        a->guest = 0;
        a->ready = 0;
        a->layer = 0;
      }
    }
  }
  reset_scene_data(&b->layers[0]);
  reset_scene_data(&b->layers[1]);
  b->layerCount = t->count;
  /* Each layout has a reuse pass and an allocation pass. */
  {
    int i;
    if (t->kind == 1) {
      for (i = 0; i < b->layerCount; i++)
        reuse_source(LAYER(b, i), t, 0);
      if (is_pair(t)) {
        for (i = 0; i < b->layerCount; i++)
          reuse_target(LAYER(b, i), t, 0);
      } else {
        SceneLayer *l = &b->layers[0];
        for (i = 0; i < t->shots[0].hits.count; i++)
          reuse_target(l, t, i);
      }
      for (i = 0; i < b->layerCount; i++)
        acquire_source(LAYER(b, i), t, 0);
      if (is_pair(t)) {
        for (i = 0; i < b->layerCount; i++)
          acquire_target(LAYER(b, i), t, 0);
      } else {
        SceneLayer *l = &b->layers[0];
        for (i = 0; i < t->shots[0].hits.count; i++)
          acquire_target(l, t, i);
        if (b->layerCount > 1) {
          /* Shared target slots: the second shot inherits only the index. */
          Shot *a = &t->shots[0], *d = &t->shots[1];
          i = 0;
          if (i < d->hits.count) {
            Target *from = a->hits.targets;
            Target *to = d->hits.targets;
            u32 *c = &d->hits.count;
            do {
              to->index = from->index;
              from++;
              to++;
              i++;
            } while (i < *c);
          }
        }
      }
    } else {
      Shot *q;
      int i;
      Shot *v;
      u32 *h;
      if (t->action->triple) {
        for (i = 0; i < 3; i++)
          reuse_source(&b->layers[0], t, i);
        {
          i = 0;
          h = &t->shots[0].hits.count;
          for (; i < t->shots[0].hits.count; i++)
            reuse_target(&b->layers[0], t, i);
        }
      } else {
        i = 0;
        q = &t->shots[0];
        for (; i < q->count; i++)
          reuse_source(&b->layers[0], t, i);
        {
          i = 0;
          h = &t->shots[0].hits.count;
          for (; i < t->shots[0].hits.count; i++)
            reuse_target(&b->layers[0], t, i);
        }
      }
      if (t->action->triple) {
        for (i = 0; i < 3; i++)
          acquire_source(&b->layers[0], t, i);
        {
          i = 0;
          if (i < *h)
            do {
              acquire_target(&b->layers[0], t, i);
              i++;
            } while (i < t->shots[0].hits.count);
        }
      } else {
        i = 0;
        v = &t->shots[0];
        for (; i < v->count; i++)
          acquire_source(&b->layers[0], t, i);
        {
          i = 0;
          if (i < *h)
            do {
              acquire_target(&b->layers[0], t, i);
              i++;
            } while (i < t->shots[0].hits.count);
        }
      }
    }
  }
}
