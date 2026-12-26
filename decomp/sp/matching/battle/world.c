#include "ak.h"
static inline void clear_bins(void) {
  BinCursor i;
  for (i = 0; i < 1024; i++)
    clear_bin(&renderer.bins[i]);
}
static inline u8 active_node(void *live) { return live != 0; }

/* 0030E7B0 */
u16 battle_tick(Battle *b) {
  Playback *p = &playback;
  u32 i;
  u16 result;
  copy_transform(&b->transform, &world_default);
  combine_matrix(&b->transform, 0);
  /* Source order follows the case blocks, not numeric opcode order.
   * Slot 4 shares the out-of-range assertion. */
  switch (b->script.op[b->script.current].code) {
  case 0:
    orient_actors(b);
    break;
  case 1:
    start_actors(b);
    break;
  case 2:
    release_guests(b);
    break;
  case 3:
    await_actor(b);
    break;
  case 7:
    reset_scenes(b);
    break;
  case 8:
    place_previous(b);
    break;
  case 9:
    configure_scenes(b);
    break;
  case 10:
    queue_turn(b);
    break;
  case 5:
    request_world(b);
    break;
  case 6:
    load_world(b);
    break;
  case 34:
    cache_actor_icons(b);
    break;
  case 12:
    split_cutin(b);
    break;
  case 11:
    standard_cutin(b);
    break;
  case 13:
    begin_overlay(b);
    break;
  case 14:
    finish_overlay(b);
    break;
  case 15:
    queue_portrait(b);
    break;
  case 16:
    start_layers(b);
    break;
  case 17:
    wait_layers(b);
    break;
  case 18:
    await_cues(b);
    break;
  case 19:
    cache_portraits(b);
    break;
  case 20:
    await_portraits(b);
    break;
  case 21:
    show_actor_info(b);
    break;
  case 22:
    await_info(b);
    break;
  case 23:
    setup_screen(b);
    break;
  case 24:
    fade_command(b);
    break;
  case 25:
    await_fade(b);
    break;
  case 26:
    mist_command(b);
    break;
  case 27:
    await_mist(b);
    break;
  case 35:
    arrange_formation(b);
    break;
  case 29:
    place_pair(b);
    break;
  case 30:
    place_single(b);
    break;
  case 31:
    place_idle(b);
    break;
  case 32:
    retire_actors(b);
    break;
  case 33:
    retire_side(b);
    break;
  case 36:
    pose_actors(b);
    break;
  case 37:
    copy_actors(b);
    break;
  case 28:
    setup_layers(b);
    break;
  case 38:
    await_target(b);
    break;
  case 39:
    wait_actors(b);
    break;
  case 41:
    queue_targets(b);
    break;
  case 40:
    stage_positions(b);
    break;
  case 42:
    prepare_targets(b);
    break;
  case 43:
    restore_group(b);
    break;
  case 44:
    restore_target(b);
    break;
  case 45:
    exchange_layers(b);
    break;
  case 46:
    relay_layer(b);
    break;
  case 47:
    drop_layers(b);
    break;
  case 48:
    terminate_battle(b);
    break;
  case 50:
    hold_stage(b);
    break;
  case 49:
    queue_followup(b);
    break;
  default:
    script_error(world_error, world_source, AK_VERSION(4803, 3955));
    break;
  }
  {
    SceneLayer *layer;
    for (i = 0, layer = b->layers; i < 2; i++, layer++) {
      if (active_node(layer->live)) {
        clear_bins();
        tick_scene(layer);
        submit_bins(&renderer);
      }
    }
  }
  clear_bins();
  set_clip(&renderer, clip_left, clip_right, clip_top, clip_bottom);
  {
    int j;
    Actors *side;
    for (i = 0, side = b->sides; i < 2; i++, side++) {

      for (j = 0; j < 4; j++)
        tick_actor(&side->actors[j]);
    }
  }
  {
    Hud *node = &b->hud;
    copy_transform(&node->transform, &hud_default);
    combine_matrix(&node->transform, &b->transform);
    if (active_node(node->live))
      tick_hud(node);
  }
  if (active_node(b->background.live))
    tick_background(&b->background);
  {
    Mist *node = &b->overlay;
    copy_transform(&node->transform, &overlay_default);
    combine_matrix(&node->transform, &b->transform);
    if (active_node(node->live))
      tick_overlay(node);
  }
  {
    Node *node = &b->fade;
    copy_transform(&node->transform, &overlay_default);
    combine_matrix(&node->transform, &b->transform);
    if (active_node(node->live))
      tick_fade(node);
  }
  result = 0;
  if (force_end)
    result = 1;
  else if (p->exit) {
    if (p->ending) {
      if (p->waiting) {
        result = 0;
      } else {
        release_cues();
        result = p->exit;
      }
    } else {
      p->ending = 1;
      if (opacity(&b->fade) < 1.0f)
        tween_opacity(&b->fade, 0.0f, 1.0f, AK_VERSION(1, 15));
      result = 0;
    }
  }
  submit_bins(&renderer);
  return result;
}
