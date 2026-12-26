#include "ak.h"

/* 002ED1A0 */
void init_animation(Renderer *r) {
  int i;
  r->force_end = 0;
#ifdef SRWZ_MAINLINE
  reset_playback(&r->input, r->context->alternate);
#else
  reset_playback(&r->input, r->context->alternate, r->context->show_alt);
#endif
  screen_transform(&r->world);
  half_transform(&r->hud, 479.0f);
  half_transform(&r->panel, panel_depth);
  clear_transform(&r->overlay);
  r->first_reversal = 0;
  r->direction = r->context->side;
  r->reverse = 0;
  init_data(&r->files);
  if (r->context->show_portrait)
    init_portraits(&portraits);
  reset_texture_state(r);
  for (i = 0; i < 1280; i++)
    sprite_init(&r->sprites[i].image);
  for (i = 0; i < 32; i++) {

    init_track(&r->parts[i].track, (Bin *)r->node_pool);
    cursor_clear(&r->parts[i].cursor);
    r->parts[i].tag_override = 0;
  }
  for (i = 0; i < 9; i++) {

    r->shadows[i].tags[1] = 0;
    r->shadows[i].tags[4] = 0;
    r->shadows[i].tags[2] = 0;
    r->shadows[i].tags[3] = 0;
    r->shadows[i].tags[0] = 0;
    r->shadows[i].tags[6] = 0;
    r->shadows[i].state = 0;
    r->shadows[i].type = 0;
    r->shadows[i].live = 0;
  }
}

/* 002ED3C0 */
void close_animation(Renderer *r) {
  reset_data(&r->files);
  if (r->context->show_portrait)
    release_portraits(&portraits);
}
