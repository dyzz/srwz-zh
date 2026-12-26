#include "ak.h"

/* 00305230 */
void clear_parts(SceneLayer *s) {
  if (s->part) {
    release_part(s->part);
    s->part = 0;
    s->info->active = 0;
  }
  if (s->other) {
    release_part(s->other);
    s->other = 0;
  }
  s->script.current++;
}

/* 003052A0 */
void clear_scene(SceneLayer *s) {
  int i;
  for (i = 0; i < 3; i++)
    reset_data(s->entries[i]);
  reset_data(s->payload[0]);
  reset_data(s->payload[2]);
  reset_data(s->payload[1]);
  if (s->part) {
    release_part(s->part);
    s->part = 0;
    s->info->active = 0;
  }
  if (s->other) {
    release_part(s->other);
    s->other = 0;
  }
  s->script.current++;
}

/* 00305360 */
void start_part(SceneLayer *s, u8 delay) {
  Part *p;
  u8 layer, bank;
  if (s->part) {
    script_error(part_busy, scene_source, AK_VERSION(2032, 1902));
    release_part(s->part);
  }
  s->part = free_part(&renderer);
  s->part->loops = -1;
  p = s->part;
  layer = s->tags[0];
  bank = s->mode;
  p->cursor.bank = bank;
  p->cursor.actor = layer;
  p->cursor.groupId = s->variant;
  p = s->part;
  p->tag_override = 0;
  p->delay = delay;
  bind_part(s->part, s, s->info->pose, 0);
  s->running = 1;
  s->script.current++;
}

/* 00305430 */
void start_delayed(SceneLayer *s) { start_part(s, 30); }

/* 00305440 */
void start_immediate(SceneLayer *s) { start_part(s, 0); }

/* 00305450 */
void apply_scene_actors(SceneLayer *s) {
  set_scene_actors(s);
  s->script.current++;
}

/* 00305480 */
void scene_hold(SceneLayer *s) {}

/* Keep the scene pointer live for the tag load before preparing the cue. */
#if defined(__MWERKS__) && !defined(SP_DEFAULT_PROPAGATION)
#pragma opt_propagation off
#endif

/* 00305490 */
void scene_cues(SceneLayer *s) {
  SceneLayer *p = s;
#ifdef SRWZ_MAINLINE
  if (context->show_portrait) {
#else
  {
#endif
    SceneData *d = &p->data;
    prepare_layer_data(d, 0, -1, p->tags[2]);
  }
  p->script.current++;
}

#if defined(__MWERKS__) && !defined(SP_DEFAULT_PROPAGATION)
#pragma opt_propagation reset
#endif

/* 003054D0 */
void wait_scene_cues(SceneLayer *s) {
#ifdef SRWZ_MAINLINE
  if (!context->show_portrait || !channel_for_layer(s->tags[2]) ||
      playback.skip)
#else
  if (!cue_by_id(s->tags[2]) || playback.skip)
#endif
    s->script.current++;
}

/* 00305520 */
void trigger_gate(SceneLayer *s) {
  start_gate(&s->gate, (u8)(s->locked - 1));
  s->script.current++;
}

/* 00305560 */
void wait_gate(SceneLayer *s) {
  if (s->gate.widget.state <= 0)
    s->script.current++;
}
