#include "ak.h"

/* 00303BD0 */
void init_scene_data(SceneLayer *s) {
  int i;
  s->tags[1] = 0;
  s->tags[4] = 0;
  s->tags[2] = 0;
  s->tags[3] = 0;
  s->tags[0] = 0;
  s->tags[6] = 0;
  s->state = 0;
  s->type = 0;
  s->live = 0;
  s->assets[0] = 0;
  s->assets[1] = 0;
  s->assets[2] = 0;
  s->standard = 0;
  s->extra_data = 0;
  s->split = 0;
  init_data(s->payload[0]);
  init_data(s->payload[1]);
  init_data(s->payload[2]);
  for (i = 0; i < 3; i++)
    init_data(s->entries[i]);
  init_secondary(&s->second);
  init_primary(&s->first);
  init_panel(&s->panel);
  init_targets(&s->targets);
  init_gate(&s->gate);
  init_cue_data(&s->data, &portraits, &s->window);
}

/* 00303CC0 */
void reset_scene_data(SceneLayer *s) {
  reset_targets(&s->targets);
  reset_secondary(&s->second, s->tags[2]);
  reset_primary(&s->first);
  s->gate.widget.state = 0;
  s->gate.widget.time = 0;
  reset_panel(&s->panel);
  reset_cue_data(&s->data);
  s->delay = 0;
}

/* 00303D20 */
void set_scene_actors(SceneLayer *s) {
  /* The first loop checks the scene tag. The opposing side uses
   * the layer recorded by reuse_slot or acquire_slot. */
  Turn *t = &turns[turn_index];
  int i;
  for (i = 0; i < 4; i++) {
    Actor *a = AT_INDEX(Actor, actor_groups[(u8)t->side].actors, (u8)i);
    if (a->slot >= 0 && a->tags[2] == s->tags[2] && has_anim(a))
      a->state = 6;
  }
  for (i = 0; i < 4; i++) {
    Actor *a = AT_INDEX(Actor, actor_groups[(u8)(t->side ^ 1)].actors, (u8)i);
    if (a->slot >= 0 && a->layer == s->tags[2] && has_anim(a))
      a->state = 6;
  }
}

/* 00303E60 */
void queue_scene_reset(SceneLayer *s) {
  int enabled = !s->locked;
  if (enabled) {
    s->script.count = 0;
    s->script.used = 0;
    s->script.current = 0;
    queue_op(&s->script, 13, 0);
    queue_op(&s->script, 15, 0);
    s->variant = 0;
    s->variant += (u8)(scene_mode * 5);
    s->delay = s->tags[2] * 30;
  }
}

/* 00303F00 */
int prime_scene(SceneLayer *s, Turn *t, int wait) {
  s->script.count = 0;
  s->script.used = 0;
  s->script.current = 0;
  /* Bind and wait for a split scene before scheduling any delay. */
  if (t->kind == 1) {
    queue_op(&s->script, 20, 0);
    queue_op(&s->script, 21, 0);
  }
  if (s->delay > 0)
    queue_op(&s->script, 32, 0);
  switch ((u8)s->locked) {
  case 0:
    if (t->kind != 1) {
      queue_op(&s->script, 16, 0);
      queue_op(&s->script, 17, 0);
    }
    queue_op(&s->script, 33, 0);
    queue_op(&s->script, 30, 0);
    break;
  case 1:
    if (t->kind == 1) {
      queue_op(&s->script, 28, 0);
      queue_op(&s->script, 29, 0);
    } else {
      queue_op(&s->script, 16, 0);
      queue_op(&s->script, 17, 0);
    }
    break;
  default:
    queue_op(&s->script, 28, 0);
    if (t->kind != 1) {
      queue_op(&s->script, 16, 0);
      queue_op(&s->script, 17, 0);
    }
    queue_op(&s->script, 29, 0);
  }
  queue_op(&s->script, 31, 0);
  return wait;
}

/* 003040C0 */
int layer_ready(SceneLayer *s) {
  int i, j;
  for (i = 0; i < 2; i++)
    for (j = 0; j < 4; j++) {
      Actor *a = &AT_INDEX(Actors, actor_groups, i)->actors[j];
      if (a->tags[2] == s->tags[2] && has_anim(a) && a->state != 4)
        return 0;
    }
  return 1;
}
