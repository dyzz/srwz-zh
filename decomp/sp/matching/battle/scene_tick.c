#include "ak.h"

/* 00306650 */
u16 tick_scene(SceneLayer *s) {
  u16 result = 0;
  int i;
  Actors *side;
  int j;
  Turn *t;
  const SceneWindow *win;
  switch (command(s)) {
  case 0:
    scene_idle(s);
    break;
  case 1:
    await_scene(s);
    break;
  case 2:
    request_scene(s);
    break;
  case 4:
    await_triple(s);
    break;
  case 3:
    request_triple(s);
    break;
  case 6:
    await_member(s);
    break;
  case 5:
    request_member(s);
    break;
  case 9:
    request_extra(s);
    break;
  case 10:
    await_extra(s);
    break;
  case 7:
    request_standard(s);
    break;
  case 8:
    await_standard(s);
    break;
  case 18:
    request_split(s);
    break;
  case 19:
    await_split(s);
    break;
  case 20:
    bind_split(s);
    break;
  case 21:
    wait_split(s);
    break;
  case 11:
    clear_parts(s);
    break;
  case 12:
    clear_scene(s);
    break;
  case 13:
    start_immediate(s);
    break;
  case 14:
    start_delayed(s);
    break;
  case 16:
    scene_cues(s);
    break;
  case 17:
    wait_scene_cues(s);
    break;
  case 28:
    trigger_gate(s);
    break;
  case 29:
    wait_gate(s);
    break;
  case 15:
  case 30:
  case 31:
    scene_hold(s);
    break;
  case 22:
    request_bundle(s);
    break;
  case 23:
    await_bundle(s);
    break;
  case 24:
    queue_standard_cues(s);
    break;
  case 25:
    queue_split_cues(s);
    break;
  case 26:
    request_bank(s);
    break;
  case 27:
    await_bank(s);
    break;
  case 32:
    wait_delay(s);
    break;
  case 33:
    apply_scene_actors(s);
    break;

  default:
    script_error(bad_scene_command, scene_source, AK_VERSION(3249, 2924));
    break;
  }
  win = &scene_windows[s->info->reset];
  set_clip(&renderer, win->left, win->right, win->top, win->bottom);
  /* Keep the original read order around the two external calls. */
  {
    const volatile SceneLayer *frame = s;
    Transform *owner = frame->owner;
    u32 rev = reverse_side;
    LayerInfo *info = frame->info;
    compose_scene(info, owner, rev);
  }
  s->info->active = 0;
  if (s->part) {
    u16 code = command(s);
    switch (code) {
    case 30:
    case 31:
      s->info->active = 1;
      result = tick_part(s->part);
      break;
    }
    if (result > 0 && command(s) != 31)
      s->script.current++;
  }
  t = &turns[turn_index];
  if (!s->hidden) {
    open_view(s->info);
    for (i = 0; i < 2; i++) {
      side = AT_INDEX(Actors, actor_groups, i);
      for (j = 0; j < 4; j++) {
        Actor *a = &side->actors[j];
        if (a->tags[2] == s->tags[2])
          render_actor(a);
      }
    }
    if (t->kind == 1 && s->other) {
      result = tick_part(s->other);
      if (result > 0) {
        release_part(s->other);
        s->other = 0;
      }
    }
    close_view(s->info);
#ifdef SRWZ_MAINLINE
    if (context->show_targets) {
      draw_secondary(&s->second, s->info->view, s->info->reset);
      draw_gate(&s->gate, s->info->view, s->info->reset);
#else
    if (context->show_gate) {
      draw_secondary(&s->second, s->info->view, s->info->reset);
      draw_gate(&s->gate, s->info->view, s->info->reset);
    }
    if (context->show_targets) {
#endif
      draw_target_a(&s->targets, s->info->view, s->info->reset);
      draw_target_b(&s->targets, s->info->view, s->info->reset);
      draw_target_c(&s->targets, s->info->view, s->info->reset);
    }
    if (context->show_panel) {
      draw_primary(&s->first, s->info->view, s->info->reset);
      draw_panel(&s->panel, s->info->view, s->info->reset);
    }
  }
  if (!playback.lock) {
    step_widget(&s->second.widget);
    step_primary(&s->first);
    step_targets(&s->targets);
    step_widget(&s->gate.widget);
    step_panel(&s->panel);
  }
#ifdef SRWZ_MAINLINE
  if (context->show_portrait) {
#else
  {
#endif
    const volatile SceneLayer *layer = s;
    u8 slot = layer->tags[2];
    u8 hidden = layer->hidden;
    gfx = render_cues(&s->data, gfx, hidden, slot);
  }
  return result;
}
