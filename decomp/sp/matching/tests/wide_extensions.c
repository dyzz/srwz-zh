/* Look for extensions in the finished tracks, without consulting the bake
 * tables. Report geometry here, then check the actual pixels in Python. */
#include "wide_check.c"

static void extension_bounds(int k, const WideView *view, float box[4]) {
  const Sprite *p = &draws[k].img;
  Transform moved, seen = *placed(&moved, &scan_poses[k], view);
  seen.world.m.f[3][0] -= WIDE_CENTRE;
  seen.world.m.f[3][1] -= WIDE_CENTRE;
  spread(p, &seen);
  for (int c = 0; c < 4; c++) {
    Vector v = {.v = {p->cx + (c & 1 ? p->u : 0), p->cy + (c & 2 ? p->v : 0), 0, 1}};
    transform_point((Matrix *)&seen.world.m, &v);
    for (int a = 0; a < 2; a++) {
      if (!c || v.v[a] < box[2*a])
        box[2*a] = v.v[a];
      if (!c || v.v[a] > box[2*a+1])
        box[2*a+1] = v.v[a];
    }
  }
}

static int same_piece(const Draw *a, const Draw *b, const Loaded *seq) {
  const Sprite *p = &a->img, *q = &b->img;
  return a->inst == b->inst && seq->parents[a->track] == seq->parents[b->track]
      && q->b == p->b && p->u == q->u && p->v == q->v && p->du == q->du && p->dv == q->dv
      && p->m[2] == q->m[2] && p->m[3] == q->m[3];
}

/* Output per group: instance, parent, first track, count (one for a flat
 * fill), bounds in scene units, step along a chain of repeated pieces. */
int extension_candidates(const Inst *inst, int n, float *out, int max) {
  int count = collect(inst, n, 1), found = 0;
  WideView view = frame_view();
  for (int k = 0; k < count; k++) {
    const Draw *d = &draws[k];
    const Sprite *p = &d->img;
    Loaded *seq = &loaded[inst[d->inst].handle];
    Sprite source;
    int parent = seq->parents[d->track] + seq->camera;
    float box[4], dx = 0, dy = 0;
    int copies = 1;
    if (!(p->b & WIDE_HIDDEN) || !WIDE_SHOWS(p) || !p->u || !p->v)
      continue;
    if (p->b & B_SOLID) {
      extension_bounds(k, &view, box);
      /* A tall, broad slab beginning around the old frame edge. */
      if (box[1]-box[0] < 40 || box[3]-box[2] < 48 ||
          !(fabsf(box[0]-LINE43) <= 48 || fabsf(box[1]+LINE43) <= 48))
        continue;
      /* Filling across a full-screen fade is common. Look for an added
       * slab larger than the original patch that it prolongs. */
      sample_at(seq, parent, inst[d->inst].time, &source);
      if (p->v <= source.v && p->u <= source.u)
        continue;
    } else {
      float last[4];
      while (k+copies < count && draws[k+copies].track == d->track+copies &&
             same_piece(d, draws+k+copies, seq))
        copies++;
      if (copies < 3)
        continue;
      extension_bounds(k, &view, box);
      k += copies-1;
      extension_bounds(k, &view, last);
      dx = (last[0]-box[0]) / (copies-1);
      dy = (last[2]-box[2]) / (copies-1);
      /* Another camera may tilt the same repeated bend past 45 degrees.
       * Keep the crosswise ones, including a diagonal entering a corner.
       * A narrow chain travelling its own length is still ordinary. */
      if (1.5f*fabsf(dy) < fabsf(dx) || fabsf(dy) < 3 ||
          box[1]-box[0] < 2*fmaxf(fabsf(dx), fabsf(dy)))
        continue;
      sample_at(seq, parent, inst[d->inst].time, &source);
      if (2*p->u*p->v < source.u*source.v)
        continue;
      for (int a = 0; a < 4; a++)
        box[a] = a & 1 ? fmaxf(last[a], box[a]) : fminf(last[a], box[a]);
    }
    if (box[0] >= EDGE || box[1] <= -EDGE || box[2] >= 112 || box[3] <= -112 ||
        (box[0] > -LINE43 && box[1] < LINE43))
      continue;
    if (found >= max)
      return -1;
    out[0] = d->inst;
    out[1] = parent;
    out[2] = d->track;
    out[3] = copies;
    memcpy(out+4, box, sizeof box);
    out[8] = dx;
    out[9] = dy;
    out += 10;
    found++;
  }
  return found;
}

/* A small, solid backing behind a moving sprite can grow in two directions
 * at once. Each side and the corner may look innocuous on its own. */
static int flat_child(const Draw *d, const Loaded *seq, int j, int parent) {
  const Sprite *p = &d->img;
  return d->inst == j && seq->parents[d->track] + seq->camera == parent &&
         (p->b & B_SOLID) && (p->b & WIDE_HIDDEN) && WIDE_SHOWS(p) && p->u && p->v;
}

int small_fills(const Inst *inst, int n, float *out, int max) {
  int count = collect(inst, n, 1), found = 0;
  WideView view = frame_view();
  for (int k = 0; k < count; k++) {
    const Draw *d = &draws[k];
    Loaded *seq = &loaded[inst[d->inst].handle];
    int parent = seq->parents[d->track] + seq->camera;
    if (!flat_child(d, seq, d->inst, parent))
      continue;
    Sprite src;
    sample_at(seq, parent, inst[d->inst].time, &src);
    if (src.u > 160 || src.v > 160 || src.color[3] < 48)
      continue;
    float box[4];
    extension_bounds(k, &view, box);
    if (box[0] >= EDGE || box[1] <= -EDGE || box[2] >= 112 || box[3] <= -112 ||
        (box[0] > -LINE43 && box[1] < LINE43))
      continue;
    if (found >= max)
      return -1;
    out[0] = d->inst;
    out[1] = parent;
    out[2] = d->track;
    out[3] = src.u;
    out[4] = src.v;
    out += 5;
    found++;
  }
  return found;
}

int without_fill(const Inst *inst, int n, int j, int parent, const float *bg, float *out) {
  int count = collect(inst, n, 1), widths[sizeof draws / sizeof *draws] = {0};
  if (j < 0 || j >= n)
    return -1;
  Loaded *seq = &loaded[inst[j].handle];
  /* paint_frame reuses these draws at this pose. Restore them even on error. */
  for (int k = 0; k < count; k++)
    if (flat_child(&draws[k], seq, j, parent)) {
      widths[k] = draws[k].img.u;
      draws[k].img.u = 0;
    }
  int result = paint_frame(inst, n, 1, 1, EDGE, 640, 224, bg, out, GS_RANGE, -1, -1);
  for (int k = 0; k < count; k++)
    if (widths[k])
      draws[k].img.u = widths[k];
  return result;
}

/* A mode-1 clamp can draw a single texel column across the whole margin.
 * These are textured, not B_SOLID. A hidden body behind a sleeve is a
 * common source: part of the body suddenly reappears *past* the sleeve. */
int held_edges(const Inst *inst, int n, float *out, int max) {
  int count = collect(inst, n, 1), found = 0;
  WideView view = frame_view();
  for (int k = 0; k < count; k++) {
    const Draw *d = &draws[k];
    const Sprite *p = &d->img;
    if (!(p->b & WIDE_HIDDEN) || !WIDE_SHOWS(p) || !p->u || !p->v ||
        (p->b & B_SOLID) || B_MODE(p->b) != 1)
      continue;
    int axes = 0;
    for (int a = 0; a < 2; a++) {
      int width = a ? p->v : p->u;
      if (!(p->b & B_REPEAT(a)) && width >= 8 &&
          p->m[4+2*a] + p->m[5+2*a] >= width)
        axes |= 1 << a;
    }
    if (!axes)
      continue;
    float box[4];
    extension_bounds(k, &view, box);
    if (box[0] >= EDGE || box[1] <= -EDGE || box[2] >= 112 || box[3] <= -112 ||
        (box[0] > -LINE43 && box[1] < LINE43))
      continue;
    if (found >= max)
      return -1;
    Loaded *seq = &loaded[inst[d->inst].handle];
    out[0] = d->inst;
    out[1] = seq->parents[d->track] + seq->camera;
    out[2] = d->track;
    out[3] = axes;
    out[4] = (box[0] <= -LINE43 ? 1 : 0) | (box[1] >= LINE43 ? 2 : 0);
    out += 5;
    found++;
  }
  return found;
}

/* Recompose the requested margin at the same sample centres as edge_without.
 * Do not reset, paint or read the unused middle of a 640x224 canvas. */
int edge_columns(const Inst *inst, int n, int j, int track, int first, int last,
                 const float *bg, float *out) {
  Canvas at = {-EDGE, 2 * EDGE, 640, 224, 1};
  if (first < 0 || last >= at.nx || first > last)
    return -1;
  int count = collect(inst, n, 1);
  WideView view = frame_view();
  for (int y = 0; y < at.ny; y++) {
    for (int x = first; x <= last; x++) {
      int i = y * at.nx + x;
      shot_alpha[i] = 128;
      shot_depth[i] = -1e9f;
      memcpy(out + 3*i, bg, 3 * sizeof *bg);
    }
  }
  for (int k = 0; k < count; k++) {
    const Draw *d = &draws[k];
    if ((d->inst == j && d->track == track) || !d->img.u || !WIDE_SHOWS(&d->img))
      continue;
    Transform moved, seen = *placed(&moved, &scan_poses[k], &view);
    seen.world.m.f[3][0] -= WIDE_CENTRE;
    seen.world.m.f[3][1] -= WIDE_CENTRE;
    spread(&d->img, &seen);
    shot_columns(&scan_icons[k], &seen, d->bank, &at, GS_RANGE, out, first, last);
  }
  return count;
}

/* A large plate reaching into a margin can miss the edge when the camera
 * turns. Include the original pictures: the missing extension may never
 * have been made. Small foreground sprites cannot veto checking a side. */
int mask_sides(const Inst *inst, int n) {
  int count = collect(inst, n, 1), sides = 0;
  WideView view = frame_view();
  for (int k = 0; k < count && sides != 3; k++) {
    const Sprite *p = &draws[k].img;
    if (!WIDE_SHOWS(p) || !p->u || !p->v)
      continue;
    float box[4];
    extension_bounds(k, &view, box);
    if (box[1] - box[0] < LINE43 || box[3] - box[2] < 6 ||
        box[3] <= -112 || box[2] >= 112)
      continue;
    if (box[0] < -LINE43 && box[1] > -EDGE)
      sides |= 1;
    if (box[1] > LINE43 && box[0] < EDGE)
      sides |= 2;
  }
  return sides;
}
