/* What test_wide_rules.py asks of the rules besides. */
#include "wide_bake.c"

/* Like firm_places: collect every source first and only then read the texels.
 * A later layer must not replace an earlier layer's decoded indices. */
int simultaneous_pages(void) {
  Texels sources[19 * 2 * 8];
  int count = 0;
  for (int bank = 0; bank < 19; bank++)
    for (int group = 0; group < 2; group++)
      for (int picture = 0; picture < 8; picture++) {
        Icon icon = {0};
        icon.image.m[3] = group + 4 * picture;
        icon.image.u = icon.image.v = 1;
        if (shot_source(&icon, bank, &sources[count]))
          count++;
      }
  for (int i = 0; i < count; i++) {
    const Texels *s = &sources[i];
    if (shot_texel(s, 0, 0) != texel(s->info, s->pixels, s->clut, 0, 0, 0))
      return -1;
  }
  return count;
}

/* One texel as read_edge reads it: palette RGBA of (x, y). */
int wide_texel(int bank, int m2, int m3, int x, int y, int *out) {
  Texture *tex = &wide_renderer.textures[bank].slot[m3 & 3];
  TextureEntry *e = &tex->pictures[(m3 >> 2) & 15];
  Picture *info = e->info;
  const u8 *clut = tex->palettes[m2 & 7], *pixels = e->pixels, *t;
  if (!info || !clut || !pixels)
    return -1;
  t = texel(info, pixels, clut, m2 >> 3 & 31, x, y);
  for (int k = 0; k < 4; k++)
    out[k] = t[k];
  return info->format * 10000 + info->width;
}

/* What a frame's pictures ask in the full screen: out has room for 4,096. */
int bake_frame(const Inst *inst, int n, float face, BakeDraw *out) {
  int count = frame_asks(inst, n, face, WIDE_HALF169, 0, 0, frame_out);
  for (int i = 0; i < count; i++)
    out[i] = frame_out[i].full;
  return count;
}

Aim play_aim; /* what wide_figure said of the last frame */
/* wide_figure for one frame. */
int figure_frame(const Inst *inst, int n, float face) {
  collect(inst, n, face);
  wide_figure(&wide_renderer, scan_bins, &play_aim);
  return play_aim.figure;
}

/* What read_edge says of one line: spread, most, mean, wide, count, the
 * shades. forget: drop the lines known before. 0 when it cannot be read. */
int edge_numbers(int bank, const u8 *m, int axis, int at, int from, int to,
                 int forget, float *out) {
  Icon icon;
  const EdgeLine *e;
  int i;
  memset(&icon, 0, sizeof icon);
  icon.bank = bank;
  for (i = 0; i < 4; i++)
    icon.image.m[i] = m[i];
  if (forget)
    forget_edges();
  e = read_edge(&wide_renderer, &icon, axis, at, from, to);
  if (!e)
    return 0;
  out[0] = e->spread; out[1] = e->most / 16.0f; out[2] = e->mean / 16.0f;
  out[3] = e->flags & EDGE_WIDE; out[4] = e->count;
  for (i = 0; i < KEPT; i++)
    out[5 + i] = i < e->count ? e->shade[i] : 0;
  return 1;
}

/* Which draws of a frame are halves of a strip (1), ends of a row (2) or half
 * of a wash (4): out
 * gets the track, the rule, the page, the source rectangle. */
int strip_frame(const Inst *inst, int n, float face, int *out, int max) {
  WideShot view = play_view;
  int count = collect(inst, n, face), k, found = 0;
  for (k = 0; k < count; k++) {
    Draw *d = &draws[k];
    const Icon *icon = &scan_icons[k];
    const Sprite *p = &icon->image;
    float x[4], y[4], dx, dy;
    int rule = 0, side;
    if (B_TRIANGLE(p->b) || (p->b & B_EXPLICIT) || p->u <= 0 || p->v <= 0)
      continue;
    view.bin = &scan_bins[d->bin];
    footprint(&scan_poses[k], p->cx, p->cy, p->cx + p->u, p->cy + p->v, x, y);
    if (crosses(p, x, y) != 3)
      continue;
    if (half_of_strip(&view, icon, x, y))
      rule = 1;
    if (half_of_wash(&view, icon))
      rule |= 4;
    for (side = 0; side < 2; side++)
      if (end_of_row(&view, icon, x, y, side, &dx, &dy))
        rule |= 2;
    if (!rule || found >= max)
      continue;
    out[0] = d->track; out[1] = rule; out[2] = p->m[2] << 8 | p->m[3];
    out[3] = p->du & 511; out[4] = p->dv & 511; out[5] = p->u; out[6] = p->v;
    out[7] = d->bank;
    out += 8;
    found++;
  }
  return found;
}
