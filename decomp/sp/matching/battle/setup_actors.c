#include "ak.h"

/* 00307F30. ActorInfo +192 indexes both the robot list and the small
 * unit icon map. Stage 34 preloads icons for both teams. */
void cache_actor_icons(Battle *b) {
  int i;
  Actors *side;
  for (i = 0; i < 2; i++) {
    int j;
    side = SIDE(b, i);
    for (j = 0; j < 8; j++) {
      int id = side->members[j]->unit_id;
      if (id > -1)
        cache_unit_icon(id, 0);
    }
  }
  b->script.current++;
}

/* 00307FD0 */
void orient_actors(Battle *b) {
  int i;
  for (i = 0; i < 2; i++) {
    int j;
    Actors *side = SIDE(b, i);
    float sign = i ? -1.0f : 1.0f;
    for (j = 0; j < 4; j++)
      face_actor(&side->actors[j], sign);
  }
  b->script.current++;
}

/* 00308080 */
void start_actors(Battle *b) {
  int i;
  int j;
  Actor *a;
  for (i = 0; i < b->layerCount; i++)
    if (!layer_ready(LAYER(b, i)))
      return;
  for (i = 0; i < 2; i++) {
    Actors *side;
    side = SIDE(b, i);
    for (j = 0; j < 4; j++) {
      a = &side->actors[j];
      if (a->slot < 0) {
        if (has_anim(a))
          a->state = 6;
      } else if (a->ready)
        a->state = 1;
    }
  }
  b->script.current++;
}

/* 00308180 */
void release_guests(Battle *b) {
  int i, j;
  Actor *a;
  for (i = 0; i < 2; i++) {
    Actors *side = SIDE(b, i);
    /* MWCC keeps two traversal pointers across release_actor. */
    Actors *pos = SIDE(b, i);
    for (j = 0; j < 4; j++) {
      a = &side->actors[j];
      if (a->guest) {
        reset_data(a->payload);
        release_actor(a);
        reset_data(pos->actors[j].payload);
        remove_actor(&renderer, (u8)i, (u8)j);
      }
    }
  }
  b->script.current++;
}

/* 00308250 */
void await_actor(Battle *b) {
  u8 *p = params(b);
  Actor *a = &SIDE(b, p[0])->actors[p[1]];
  switch (a->state) {
  case 0:
  case 1:
    a->state = 2;
    playback.waiting = 1;
    break;
  case 2:
  case 3:
    break;
  case 4:
    playback.waiting = 0;
    b->script.current++;
    break;
  }
}

/* 00308310 */
void setup_layers(Battle *b) {
  SceneData *d, *a;
  setup_screen_info(&b->hud.second, 3);
  update_info(&b->hud.second);
  a = &b->layers[0].data;
  prepare_layer_data(a, 2, -1, 0);
  d = &b->layers[1].data;
  d->resource = a->resource;
  copy_data(d->header, a->header, 24);
  copy_data(d->body, a->body, 96);
  b->script.current++;
}

/* 003083B0 */
void await_target(Battle *b) {
  Turn *t = &turns[turn_index];
  u8 *p = params(b);
  u8 slot = (u8)t->shots[0].hits.targets[p[4]].index;
  Actor *a = &SIDE(b, (u8)!t->action->side)->actors[slot];
  if (a->state == 4)
    b->script.current++;
}
