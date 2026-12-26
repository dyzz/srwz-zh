#include "ak.h"

/* 0030EFF0 */
void destroy_world(Battle *b) {
  int i;
  for (i = 0; i < 2; i++) {
    Actors *side;
    int j;
    int k;
    Actor *a;
    side = SIDE(b, i);
    for (j = 0; j < 3; j++)
      reset_data(side->resources[j]);
    for (k = 0; k < 4; k++) {
      a = &side->actors[k];
      reset_data(a->payload);
      destroy_actor(a);
    }
  }
  if (attached(b->hud.live))
    detach_camera(&b->hud);
  if (attached(b->background.live))
    detach_effects(&b->background);
  for (i = 0; i < 2; i++) {
    SceneLayer *l = LAYER(b, i);
    if (attached(l->live))
      release_scene(l);
    reset_data(l->payload[0]);
  }
  if (attached(b->overlay.live))
    detach_mist(&b->overlay);
  if (attached(b->fade.live))
    detach_mask(&b->fade);
  b->live = 0;
  if (world_store)
    destroy_store(world_store, 1);
  world_store = 0;
}
