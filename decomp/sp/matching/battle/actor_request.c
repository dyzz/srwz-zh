#include "ak.h"

/* 00302A40 */
void prepare_actor(Actor *a) {
  a->tags[2] = a->layer;
  {
    SceneLayer *layer = &scene_layers[a->tags[2]];
    a->scene = layer->info;
  }
}

/* 00302A70 */
void idle_actor(Actor *a) {}

/* 00302A80 */
void request_actor(Actor *a) {
  void *payload;
  struct FileIndex *f;
  s16 id;
  int *row;
  if (!a->member) {
    script_error(missing_actor, robot_header, AK_VERSION(152, 147));
    id = -1;
  } else
    id = a->member->asset;
  f = &context->units;
  payload = a->payload;
  a->asset = get_store_slot(get_store(), a->mark);
  row = &f->offsets[id];
  request_data(f->id, row[0], row[1] - row[0], payload, a->asset);
  a->state = 3;
}
