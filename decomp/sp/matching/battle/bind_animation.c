#include "ak.h"

/* 002ED070 */
void bind_animation(Renderer *r, Context *c, int first) {
  u32 i;
  int j;
  /* Two object pools precede the queue of draw packets. */
  r->context = c;
  materialize_pool((Bin *)r->sprite_pool, r->sprite_tags, 1280, 64, r->sprites);
  materialize_pool((Bin *)r->node_pool, r->node_tags, 1280, 512, r->nodes);
  battle_depth = 33280.0f;
  init_bins(r, (Bin *)r->packet_pool, (u16)first);
  for (i = 0; i < 3; i++)
    init_notice(&r->notices[i]);
  for (j = 0; j < 2; j++)
    init_view(&r->scenes[j], active_battle.background.maps, j);
}
