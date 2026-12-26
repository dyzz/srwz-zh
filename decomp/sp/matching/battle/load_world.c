#include "ak.h"

/* 0030A8D0 */
void request_world(Battle *b) {
  int *r;
  Context *c;
  Files *files;
  c = context;
  r = c->offsets;
  files = &renderer.files;
  files->start = r[0];
  files->next = r[1];
  request_data(c->id, files->start, r[2] - files->start, files, 0);
  playback.waiting = 1;
  b->script.current++;
}

/* 0030A950 */
void load_world(Battle *b) {
  Files *f;
  if (loading())
    return;
  f = &renderer.files;
  f->offsets = (u32 *)f->base;
  f->data = f->base + f->next - f->start;
  assign_bank(&renderer.catalog, 11,
              import_resource(&renderer.catalog, f->data + f->offsets[0], 11));
  assign_bank(&renderer.catalog, 9,
              import_resource(&renderer.catalog, f->data + f->offsets[1], 11));
  bind_texture(&renderer, 11, 1, f->data + f->offsets[2]);
  bind_texture(&renderer, 16, 1, f->data + f->offsets[3]);
  init_hud(&b->hud, b, &b->transform, 0);
  playback.waiting = 0;
  b->script.current++;
}

/* 0030AA90 */
void await_cues(Battle *b) {
  if (playback.skip || !cues_busy())
    b->script.current++;
}

/* Keep the two address calculations for profile and data separate. */
#if defined(__MWERKS__) && !defined(SP_DEFAULT_PROPAGATION)
#pragma opt_propagation off
#endif

/* 0030AAE0 */
void queue_portrait(Battle *b) {
  Profile *p;
  ActorInfo *i;
  i = turn_side(b, 0)->members[0];
  p = &i->profile;
  portraits.count = 0;
  add_portrait(&portraits, i->profile.pilots[0].face, 0, &p->pilots[0].data);
  start_portraits(&portraits, 1);
  b->layers[0].data.resource = -1;
  b->layers[1].data.resource = -1;
  playback.waiting = 1;
  b->script.current++;
}

#if defined(__MWERKS__) && !defined(SP_DEFAULT_PROPAGATION)
#pragma opt_propagation reset
#endif

/* 0030AB70 */
void cache_portraits(Battle *b) {
  start_portraits(&portraits, 0);
  b->layers[0].data.resource = -1;
  b->layers[1].data.resource = -1;
  playback.waiting = 1;
  b->script.current++;
}

/* 0030ABD0 */
void await_portraits(Battle *b) {
  if (!portraits_busy(&portraits)) {
    playback.waiting = 0;
    b->script.current++;
  }
}

/* 0030AC20 */
void show_actor_info(Battle *b) {
  Actors *side = &actor_groups[context->side];
  setup_actor_info(&b->hud.info, side->team->key);
  update_info(&b->hud.info);
  b->script.current++;
}

/* 0030AC90 */
void await_info(Battle *b) {
  if (b->hud.info.widget.state <= 0)
    b->script.current++;
}
