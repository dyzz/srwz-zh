#include "ak.h"

/* 003078B0 */
void setup_hud(Hud *h, int mode) {
  s16 x, y;
  init_lower_band(&h->lower);
  init_upper_band(&h->upper);
  init_nameplate(&h->nameplate, 16);
  x = portraits.x;
  y = portraits.y;
  init_portrait_back(&h->portrait_back, x, y);
  init_portrait_front(&h->portrait_front, x, y);
  {
    Actors *side = &actor_groups[front_side];
    set_hud_color(h, side->team->color);
  }
  init_actor_info(&h->info);
  init_screen_info(&h->second);
  init_details(&h->details);
  init_alt_info(&h->extra, context->extra);
}

#ifndef SRWZ_MAINLINE
/* 00307990 */
void set_hud_color(Hud *h, int color) {
  color_band(&h->lower, color);
  color_band(&h->upper, color);
  {
    int hi = (u8)color / 16;
    int lo = (u8)color % 16;
    h->nameplate.image.m[2] = hi + lo * 8;
  }
}
#endif

/* 00307A00 */
Hud *init_hud(Hud *h, Battle *b, Transform *t, int mode) {
  h->owner = t;
  h->type = 5;
  h->live = b;
  h->tags[0] = b->tags[0];
  h->tags[1] = b->tags[1];
  h->tags[2] = b->tags[2];
  h->tags[3] = b->tags[3];
  h->tags[4] = b->tags[4];
  h->tags[5] = b->tags[5];
  h->tags[6] = b->tags[6];
  h->tags[7] = b->tags[7];
  h->lower.hidden = 0;
  h->upper.hidden = 1;
  return h;
}

/* 00307A70 */
int tick_hud(Hud *h) {
  if (!h->lower.hidden) {
    if (context->show_bands) {
      if (!h->upper.hidden) {
        draw_node(&renderer, &h->transform, &h->upper.bg);
#ifndef SRWZ_MAINLINE
        draw_node(&renderer, &h->transform, &h->upper.pattern);
#endif
        draw_node(&renderer, &h->transform, &h->upper.shade);
        draw_node(&renderer, &h->transform, &h->upper.edge);
        draw_node(&renderer, &h->transform, &h->upper.strip);
        draw_node(&renderer, &h->transform, &h->upper.trim);
      }
      draw_node(&renderer, &h->transform, &h->lower.bg);
#ifndef SRWZ_MAINLINE
      draw_node(&renderer, &h->transform, &h->lower.pattern);
#endif
      draw_node(&renderer, &h->transform, &h->lower.shade);
      draw_node(&renderer, &h->transform, &h->lower.edge);
      draw_node(&renderer, &h->transform, &h->lower.trim);
    }
    if (h->upper.hidden) {
      Part *p = hud_part;
      if (p && tick_part(p) > 0) {
        release_part(p);
        hud_part = 0;
      }
    }
    if (context->show_bands) {
      draw_node(&renderer, &h->transform, &h->lower.strip);
      draw_node(&renderer, &h->transform, &h->nameplate);
    }
    if (context->show_portrait && portraits.index >= 0) {
      draw_node(&renderer, &h->transform, &h->portrait_back);
      draw_node(&renderer, &h->transform, &portrait_icon);
      draw_node(&renderer, &h->transform, &h->portrait_front);
    }
  }
  /* The labels continue to run while both bands are hidden. */
  if (!playback.lock) {
    step_widget(&h->info.widget);
    step_widget(&h->second.widget);
    step_widget(&h->details.widget);
  }
#ifdef SRWZ_MAINLINE
  if (context->show_targets) {
#else
  if (context->alternate) {
    if (context->show_alt)
      draw_alt_info(&h->extra, &h->transform);
  } else {
#endif
    draw_actor_info(&h->info, &h->transform);
    draw_screen_info(&h->second, &h->transform);
    draw_details(&h->details, &h->transform);
  }
#ifdef SRWZ_MAINLINE
  if (context->alternate)
    draw_alt_info(&h->extra, &h->transform);
#endif
  return 0;
}
