/* What the 16:9 battle submits, for each scene layer and for the last pass.
 * Not part of SLPS_259.20.
 *
 * Nothing the game computes is changed: scenes, HUD and info boxes queue their
 * draws as in 4:3, and each is placed by a copy of its pose while the queue is
 * drawn, in the same order. Nothing is looked for or worked out here: the
 * scripts say themselves how a shot lies (view_note). */
#include "ak.h"
#include "wide_view.h"

/* What stands at a side of 4:3 moves out to that side of 16:9 by WIDE_SHIFT, at
 * its own size.
 *
 *   nameplate, portrait, the
 *   top-left labels, dialogue    left
 *   top-right label, HP and EN   right
 *   close-ups of a split scene   right, or left where that is mirrored: the
 *                                disc draws all 229 leaning on that side
 *   damage numbers, "critical"   unchanged, they belong to the scene
 *   mist, fade                   unchanged: hud_submit keeps their depth
 *                                tag at the full field width */
static float side(const SceneLayer *s, const DrawPacket *q) {
  const Hud *h = &active_battle.hud;
  const Transform *t = q->t;
  const void *p = q->p;
  if (s && !q->p->a && WIDE_CUTIN(p))
    return s->info->oriented.world.m.f[0][0] < 0 ? -WIDE_SHIFT : WIDE_SHIFT;
  if (s ? t == &s->second.pose || t == &s->gate.pose
        : p == &h->nameplate || p == &h->portrait_back ||
              p == &h->portrait_front || p == (void *)&portrait_icon ||
              p == &h->info.icon || p == &h->second.icon ||
              p == &h->extra.icon)
    return -WIDE_SHIFT;
  if (s ? p == (void *)&s->targets.icon ||
              ((u32)t >= (u32)&renderer.notices[0] &&
               (u32)t < (u32)&renderer.notices[3])
        : p == &h->details.icon)
    return WIDE_SHIFT;
  return 0;
}

/* The HUD's two 640-wide bands get 16:9's width. Their layers span 640 HUD
 * units, one per GS unit, about 0. The pattern repeats every few texels, so
 * the texel at the old outer edge keeps its place. */
#define BAND_LEFT (-427)
#ifdef SRWZ_MAINLINE
static int is_band(const HudBand *band, const void *p) {
  return p == &band->bg || p == &band->shade || p == &band->edge ||
         p == &band->strip || p == &band->trim;
}
/* Here `shade` is the pattern and `edge` the ramp that ends it, and both cover
 * half a band: the lower one's from -320 to 0, the upper one's from 320 back
 * to 0. There the last texel, -320, wraps to 704 in the GS, so its texels are
 * 704 / 320 to a unit. Explicit ends say the same for the longer half. */
static void emit_band(Renderer *r, const Sprite *p, Transform *t) {
  Icon wide = *(const Icon *)p;
  int grow = -320 - BAND_LEFT, pattern = (p->b >> 8 & 3) == 1;
  if (p->cx > 0) {
    wide.image.cx = -BAND_LEFT;
    wide.image.u = BAND_LEFT;
    if (pattern) {
      int more = grow * 704 / 320;
      wide.image.du = -more & p->m[4];
      wide.right = wide.image.du + more + 704;
      wide.bottom = p->dv + p->v;
      wide.image.b |= 1u << 28;
    }
  } else {
    wide.image.cx = BAND_LEFT;
    wide.image.u = p->u + (p->u == 640 ? 2 * grow : grow);
    if (pattern)
      wide.image.du = (p->du - grow) & p->m[4];
  }
  emit_sprite(r, &wide.image, t);
}
#else
static int is_band(const HudBand *band, const void *p) {
  return p == &band->bg || p == &band->pattern || p == &band->shade ||
         p == &band->edge || p == &band->strip || p == &band->trim;
}
static void emit_band(Renderer *r, const Sprite *p, Transform *t) {
  Icon wide = *(const Icon *)p;
  int grow = p->cx - BAND_LEFT;
  wide.image.cx = BAND_LEFT;
  wide.image.u = p->u + 2 * grow;
  if ((p->b >> 8 & 3) == 1)
    wide.image.du = (p->du - grow) & 63;
  emit_sprite(r, &wide.image, t);
}
#endif

/* In place of battle_tick's submit_bins(&renderer): per scene layer (SP
 * 0x30EC30), and with no layer for the last pass (0x30EFBC), which has the
 * HUD, mist and fade and, between the dialogue band and its text, a single
 * close-up. The switch is read once, before any draw. */
void submit_wide(Renderer *r, SceneLayer *layer) {
  WideView view;
  BinCursor i;
  if (!wide_enabled) {
    submit_bins(r);
    return;
  }
  view_note(r->bins, &view);
  /* The note speaks of a scene that fills the screen. Paired and split ones
   * are smaller, with their middle elsewhere. */
  if (layer) {
    const SceneWindow *w = &scene_windows[layer->info->reset];
    view.shift *= w->scale;
    view.lift = view.lift * w->scale + w->shift * (1 - view.zoom);
  }
  for (i = 0; i < 1024; i++) {
    Tag *tag;
    for (tag = r->bins[i].head.next; tag != &r->bins[i].tail;
         tag = tag->next) {
      DrawPacket *q = (DrawPacket *)tag->packet;
      Sprite *p = q->p;
      Transform moved, *t = q->t;
      WideView box;
      if (p->a ? ((IconBits *)&p->b)[3].high : !WIDE_SHOWS(p) || !p->u)
        continue;
      box.zoom = 1;
      box.lift = 0;
      box.shift = side(layer, q);
      if (box.shift == 0 && (layer ? p->a < 2 : !p->a && WIDE_CUTIN(p)))
        box = view;
      t = placed(&moved, t, &box);
      switch (p->a) {
      case 0:
        if (!layer && (is_band(&active_battle.hud.lower, p) ||
                       is_band(&active_battle.hud.upper, p)))
          emit_band(r, p, t);
        else
          emit_sprite(r, p, t);
        break;
      case 1:
        emit_mesh_wide(r, (MapSprite *)p, t);
        break;
      case 2:
        emit_tile(r, p, t);
        break;
      case 3:
        emit_portrait(r, p, t);
        break;
      }
    }
  }
}

/* In place of cue_text's set_draw_offset (SP 0x2FDA40). The line starts beside
 * the portrait, so it moves with it. */
void set_draw_offset_wide(const char *text, s16 x, s16 y) {
  if (wide_enabled)
    x -= (int)(WIDE_SHIFT + 0.5f);
  set_draw_offset(text, x, y);
}
