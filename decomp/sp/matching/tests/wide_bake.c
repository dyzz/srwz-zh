/* Offline side of bake_wide_pieces.py: how each picture of a frame should go
 * on past the 4:3 borders, by the rules of wide_rules.c, and the sprites
 * that do so when they are laid as children of the picture's own node. The
 * game runs none of this: it only plays the tracks that come out. */
#include "wide_play.c"

/* What one frame says of one side (2 * axis + end) of a picture. */
enum {
  BAKE_FREE,   /* 16:9 does not look past it */
  BAKE_SHOWN,  /* 4:3 shows the edge itself */
  BAKE_JOINED, /* the script has laid another tile there */
  BAKE_CLEAR,  /* nothing shows on it in this frame */
  BAKE_KEEP,   /* an object's own outline */
  BAKE_WANT,   /* goes on */
  BAKE_AWAY,   /* the picture crosses no border */
};
typedef struct {
  short need;
  signed char state, kind; /* EDGE_HOLD, EDGE_MIRROR, 3: rays */
  short inset, bottom; /* last row, from the centre, on which it must not show */
  short sight; /* of `need`, what a strip a little wider than the picture shows */
} BakeSide;
typedef struct {
  int handle, track, time, crosses, bin;
  int inst, order;
  int moved; /* the shot lays the picture elsewhere: 1 as wide as 16:9, 2 right */
  float m[6]; /* local to window: x' = m0 x + m2 y + m4 from the centre */
  BakeSide side[4];
  float row[2][2]; /* step of a row that goes on left and right, local */
  float seen[2]; /* what 16:9 shows, from the centre: the view moves it */
  float alpha; /* with what it takes from its parents */
} BakeDraw;
int bake_draw_size(void) { return sizeof(BakeDraw); }
enum { BAKE_RAYS = 3 };
/* No shot of the file is enlarged: also a solid thing that is no backdrop (a
 * gun, a hull) may have an empty line or two before the art that runs out. */
int bake_still;
int bake_low; /* see above_box */
#define RIM 3 /* lines a drawn edge takes: half clear, then a bright outline */

static int bake_side(Icon *s, Transform *pose, const float *x, const float *y,
                     int k, int side, int backdrop, float unit, BakeSide *o) {
  Sprite *p = &s->image;
  Renderer *r = &wide_renderer;
  u32 b = p->b;
  float vc[4], size;
  int line, i, inset = 0;
  if ((b & B_SOLID) || (B_MODE(b) == 1 && (b & B_REPEAT(k)))) {
    o->kind = EDGE_HOLD;
    return BAKE_WANT;
  }
  edge_tint(p, pose, k, side, vc);
  if (backdrop != 2 && sole_edge(r, s, pose, x, y, k, side)) {
    o->kind = BAKE_RAYS;
    return BAKE_WANT;
  }
  for (int deep = backdrop == 2 ? DEEP : BORDER;; deep = BORDER) {
    float lo[2], hi[2], wx[4], wy[4], bottom;
    line = edge_line(p, k, side, (int[2]){0});
    i = backdrop == 3 ? EDGE_KEEP
                      : edge_plan(r, s, k, side, vc, backdrop == 2, deep, &line, &inset);
    if (deep == BORDER || !inset || i == EDGE_KEEP || i == EDGE_CLOSED)
      break;
    /* A deep border that would show inside the 4:3 window is not skipped. */
    for (int a = 0; a < 2; a++)
      lo[a] = POS(p, a), hi[a] = lo[a] + LEN(p, a);
    if (side)
      lo[k] = hi[k] - inset, hi[k] += o->need;
    else
      hi[k] = lo[k] + inset, lo[k] -= o->need;
    footprint(pose, lo[0], lo[1], hi[0], hi[1], wx, wy);
    hidden(x, y, k, side, &bottom);
    if (!touches_43(wx, wy, bottom))
      break;
  }
  size = LEN(p, k) * unit;
  if (i == EDGE_KEEP || i == EDGE_CLOSED) {
    int in = 0, across[2];
    int step = line < (SRC(p, k) & 511) + LEN(p, k) / 2 ? 1 : -1;
    int trunk = !is_light(p) && LEN(p, !k) >= END_WIDE &&
                LEN(p, k) >= END_LONG * LEN(p, !k);
    int most = i == EDGE_CLOSED || size < RUN_LONG ? -1
               : trunk                             ? END_BORDER
               : backdrop == 2 || bake_still       ? RUN_BORDER
                                                   : 0;
    while (in <= most && !runs_out(r, s, k, side, line + step * in, vc, in && trunk))
      in++;
    int found = in <= most;
    if (in && backdrop != 2 && !trunk) {
      found = found && !is_light(p) && vc[3] >= 120;
      in += RIM;
    }
    if (!found) {
      const EdgeLine *e;
      line = edge_line(p, k, side, across);
      e = read_edge(r, s, k, line, across[0], across[1]);
      return e && e->most * edge_strength(p, vc) < SIXTEENTHS ? BAKE_CLEAR : BAKE_KEEP;
    }
    inset = in;
    i = in && trunk ? EDGE_MIRROR : EDGE_HOLD;
  }
  o->kind = i;
  o->inset = inset;
  return BAKE_WANT;
}

/* How far past side `side` of axis k the 16:9 window `l` (its corners, local)
 * looks within the picture's own breadth and `more` on either side; 0: not at
 * all. The same picture also hangs above or below the screen in many shots; it
 * must not speak for the others there. */
static float in_sight(const Sprite *p, float l[4][2], int k, int side, float more) {
  float a[12][2], b[12][2], edge = side ? POS(p, k) + LEN(p, k) : -POS(p, k), far = 0;
  int n = 4;
  for (int i = 0; i < 4; i++)
    a[i][0] = side ? l[i][k] : -l[i][k], a[i][1] = l[i][!k];
  for (int cut = 0; cut < 3; cut++) {
    int axis = cut > 0, made = 0;
    float sign = cut == 2 ? -1 : 1;
    float at = cut == 0   ? edge
               : cut == 1 ? POS(p, !k) - more
                          : -(POS(p, !k) + LEN(p, !k) + more);
    for (int i = 0; i < n; i++) {
      const float *u = a[i], *v = a[(i + 1) % n];
      float du = sign * u[axis] - at, dv = sign * v[axis] - at;
      if (du > 0)
        b[made][0] = u[0], b[made++][1] = u[1];
      if ((du > 0) != (dv > 0)) {
        float f = du / (du - dv);
        b[made][0] = u[0] + (v[0] - u[0]) * f;
        b[made++][1] = u[1] + (v[1] - u[1]) * f;
      }
    }
    n = made;
    memcpy(a, b, sizeof a);
  }
  for (int i = 0; i < n; i++)
    far = a[i][0] - edge > far ? a[i][0] - edge : far;
  return far;
}

/* How far out the pictures must reach. Paired and split turns draw their scene
 * at 0.8, so more of it shows. */
float bake_half = WIDE_HALF169;
/* Every picture of a frame, in drawing order. Triangles and what has no size
 * get no answer. */
int bake_frame(const Inst *inst, int n, float face, BakeDraw *out, int max) {
  WideShot view = play_view;
  int count = n > MAXINST ? 0 : collect(inst, n, face), found = 0;
  view.half = bake_half;
  for (int q = 0; q < count; q++) {
    Draw *d = &draws[q];
    Transform t = d->pose;
    Icon icon;
    Sprite *p = &icon.image;
    BakeDraw *o = out + found;
    float x[4], y[4], ox, oy, ex[2], ey[2], det, lo[2], hi[2], wx[4], wy[4], corner[4][2];
    int backdrop;
    memset(&icon, 0, sizeof icon);
    icon.image = d->img;
    icon.bank = d->bank;
    if (found >= max)
      return -1;
    t.world.m.f[3][0] += WIDE_CENTRE;
    t.world.m.f[3][1] += WIDE_CENTRE;
    view.bin = &scan_bins[d->bin];
    footprint(&t, p->cx, p->cy, p->cx + p->u, p->cy + p->v, x, y);
    backdrop = crosses(p, x, y);
    memset(o, 0, sizeof *o);
    if (view.layer && backdrop) {
      int all = view.layer == AIM_STRETCH;
      if (all ? backdrop == 2 && !is_light(p)
              : picture_key(&wide_renderer, &icon) == focus_keys[view.layer - 1]) {
        o->moved = all ? 1 : 2;
        for (int k = 0; k < 4 && all; k++)
          t.world.m.f[k][0] *= WIDE_ZOOM;
        t.world.m.f[3][0] += all ? WIDE_CENTRE * (1 - WIDE_ZOOM) : WIDE_SHIFT;
        footprint(&t, p->cx, p->cy, p->cx + p->u, p->cy + p->v, x, y);
      }
    }
    at(&t, 0, 0, &ox, &oy);
    at(&t, 1, 0, &ex[0], &ey[0]);
    at(&t, 0, 1, &ex[1], &ey[1]);
    for (int k = 0; k < 2; k++)
      ex[k] -= ox, ey[k] -= oy;
    det = ex[0] * ey[1] - ex[1] * ey[0];
    found++;
    o->handle = inst[d->inst].handle;
    o->track = d->track;
    o->time = inst[d->inst].time;
    o->bin = d->bin;
    o->seen[0] = WIDE_OUTER_LEFT(&view) - WIDE_CENTRE;
    o->seen[1] = WIDE_OUTER_RIGHT(&view) - WIDE_CENTRE;
    o->inst = d->inst;
    o->order = d->order;
    o->alpha = d->pose.world.rgba.v[3];
    o->m[0] = ex[0], o->m[1] = ey[0], o->m[2] = ex[1], o->m[3] = ey[1];
    o->m[4] = ox - WIDE_CENTRE, o->m[5] = oy - WIDE_CENTRE;
    if (B_TRIANGLE(p->b) || (p->b & B_EXPLICIT) || p->u <= 0 || p->v <= 0 ||
        (det > -1e-6f && det < 1e-6f))
      continue;
    o->crosses = backdrop;
    if (backdrop == 3) {
      float x0, x1, dx, dy;
      range4(x, &x0, &x1);
      for (int side = 0; side < 2; side++)
        if ((side ? x1 >= WIDE_INNER_RIGHT - SLACK : x0 <= WIDE_INNER_LEFT + SLACK) &&
            end_of_row(&view, &icon, x, y, side, &dx, &dy)) {
          o->row[side][0] = (dx * ey[1] - dy * ex[1]) / det;
          o->row[side][1] = (ex[0] * dy - ey[0] * dx) / det;
        }
      if (half_of_strip(&view, &icon, x, y) || half_of_wash(&view, &icon))
        backdrop = 2;
    }
    wx[0] = wx[3] = WIDE_OUTER_LEFT(&view);
    wx[1] = wx[2] = WIDE_OUTER_RIGHT(&view);
    wy[0] = wy[1] = WIDE_CENTRE - WIDE_HALFY;
    wy[2] = wy[3] = WIDE_CENTRE + WIDE_HALFY;
    for (int i = 0; i < 4; i++) {
      float dx = wx[i] - ox, dy = wy[i] - oy, l[2];
      l[0] = (dx * ey[1] - dy * ex[1]) / det;
      l[1] = (ex[0] * dy - ey[0] * dx) / det;
      corner[i][0] = l[0], corner[i][1] = l[1];
      for (int k = 0; k < 2; k++) {
        lo[k] = !i || l[k] < lo[k] ? l[k] : lo[k];
        hi[k] = !i || l[k] > hi[k] ? l[k] : hi[k];
      }
    }
    above_box = bake_low && is_light(p);
    for (int k = 0; k < 2; k++)
      for (int side = 0; side < 2; side++) {
        BakeSide *s = &o->side[2 * k + side];
        float need = side ? hi[k] - (POS(p, k) + LEN(p, k)) : POS(p, k) - lo[k], bottom;
        s->need = need <= 0 ? 0 : need + 1 > MAX_REACH ? MAX_REACH : (int)need + 1;
        s->bottom = WIDE_HALFY;
        s->state = !s->need                              ? BAKE_FREE
                   : !hidden(x, y, k, side, &bottom)     ? BAKE_SHOWN
                   : !backdrop                           ? BAKE_AWAY
                   : joined(&view, p, x, y, k, side)     ? BAKE_JOINED
                   : backdrop != 2 && !(p->b & B_SOLID) &&
                           is_flank(x, y, k, s->need, LEN(p, k)) &&
                           !sole_edge(&wide_renderer, &icon, &t, x, y, k, side)
                       ? BAKE_KEEP
                       : BAKE_WANT;
        if (s->need && s->state != BAKE_SHOWN)
          s->bottom = bottom - WIDE_CENTRE;
        if (s->state == BAKE_WANT)
          s->state = bake_side(&icon, &t, x, y, k, side, backdrop,
                               sqrtf(ex[k] * ex[k] + ey[k] * ey[k]), s);
        if (s->need && s->state != BAKE_SHOWN) {
          float far = in_sight(p, corner, k, side, LEN(p, !k) * 0.5f);
          int rays = s->state == BAKE_WANT && s->kind == BAKE_RAYS;
          s->sight = far + 1 > MAX_REACH ? MAX_REACH : (int)far + 1;
          if (!(rays ? far : in_sight(p, corner, k, side, 0)))
            s->state = BAKE_FREE;
        }
      }
  }
  return found;
}

/* A child of the picture's node. chain: nodes that only scale by CHAIN along
 * `along` stand between, for a scale over the 4.12 fields' 8. */
typedef struct {
  Sprite p; /* its own x, y, sx, sy; never turned */
  int chain, along;
} BakePiece;
int bake_piece_size(void) { return sizeof(BakePiece); }
enum { BAKE_TINTED = -2, BAKE_FULL = -3 };
#define MOST_SCALE 7.99f
#define CHAIN 7

/* The sprite as a child of its own node. The parent's colour holds: SHADE's
 * own tint moves into the colour. 0: that would change it. */
static int as_child(Sprite *p) {
  p->rot = 0;
  if (p->b & B_TINT) {
    if (B_MODE(p->b) == 2) {
      for (int k = 0; k < 4 && (p->b & B_SOLID); k++)
        if (p->color[k] != 128)
          return 0;
    } else
      p->b &= ~B_TINT;
  } else
    memset(p->color, 128, 4);
  if (B_MODE(p->b) == 2) {
    p->b &= ~B_TINT;
    memset(p->color, 128, 4);
  } else if (B_MODE(p->b) == 0)
    memset(p->m + 4, 0, 4);
  if (!(p->b & 0x20000000u))
    p->z = 0;
  p->b &= ~0x20000000u;
  return 1;
}
/* The picture once more in its own place, to take its part in 16:9. */
int bake_copy(Sprite *p) {
  p->b &= ~0x80400000u;
  p->x = p->y = 0;
  p->sx = p->sy = 4096;
  return as_child(p);
}

/* The pieces that carry sprite `from` on past side out[0] of X and out[1] of Y
 * (-1: not past that axis). kind and inset hold all four sides. A held side
 * reaches reach[k] units in one piece, a mirrored one in copies[k] whole
 * copies. Returns how many. */
int bake_pieces(const Sprite *from, int bank, const int *out, const int *kind,
                const int *inset, const int *reach, const int *copies,
                BakePiece *to, int max) {
  Icon icon;
  Transform t;
  Plan plan;
  const Sprite *o = &icon.image;
  int k, count, held[2] = {0, 0}, chain = 0, along = 0, rays = 0;
  int ramp = B_MODE(from->b) == 2 ? RAMP_AXIS(from->b) : -1, solid = (from->b & B_SOLID) != 0;
  reset_transform(&t);
  memset(&icon, 0, sizeof icon);
  memset(&plan, 0, sizeof plan);
  icon.image = *from;
  icon.image.b &= ~0x80400000u;
  icon.bank = bank;
  ndrawn = 0;
  for (k = 0; k < 2; k++) {
    int side = out[k];
    for (int i = 0; i < 2; i++)
      plan.inset[k][i] = inset[2 * k + i];
    if (side < 0)
      continue;
    plan.line[k][side] = edge_line(o, k, side, (int[2]){0});
    plan.line[k][side] += plan.line[k][side] < (SRC(o, k) & 511) + LEN(o, k) / 2
                              ? plan.inset[k][side] : -plan.inset[k][side];
    if (kind[2 * k + side] == EDGE_MIRROR) {
      int unit = LEN(o, k) - plan.inset[k][0] - plan.inset[k][1] - 1;
      plan.mirror[k][side] = 1;
      plan.reach[k][side] = unit > 0 ? unit * copies[k] : 0;
    } else if (kind[2 * k + side] == BAKE_RAYS) {
      rays = 1 + k;
      plan.reach[k][side] = reach[k];
    } else {
      held[k] = !solid && !(B_MODE(o->b) == 1 && (o->b & B_REPEAT(k)));
      plan.reach[k][side] = held[k] && reach[k] > 255 ? 255 : reach[k];
    }
    if (!plan.reach[k][side])
      return 0;
  }
  if (ramp >= 0 && !solid && out[ramp] < 0) {
    /* Rays beside a ramp would need the ends of the texture range, which a
     * key has no room for (TCI 125 and 130): left as they end. */
    if (rays)
      return 0;
    if (held[!ramp])
      plan.reach[!ramp][out[!ramp]] = 1; /* one line, stretched below */
  }
  if (rays) {
    spread_rays(&wide_renderer, &icon, &t, out, &plan, rays - 1, out[rays - 1]);
    held[0] = held[1] = 0;
  } else
    piece(&icon, &t, out, &plan);
  count = ndrawn;
  if (count > max || count > DRAWN)
    return BAKE_FULL;
  for (int i = 0; i < count; i++) {
    BakePiece *w = &to[i];
    Sprite *p = &w->p;
    float *m = &drawn_at[i].world.m.f[0][0];
    float scale[2] = {m[0], m[5]}, place[2] = {m[12], m[13]};
    *p = drawn[i].image;
    chain = 0;
    for (k = 0; k < 2; k++) {
      if (!held[k] || plan.reach[k][out[k]] >= reach[k])
        continue;
      /* The far part of what is held comes from a scale about the edge. */
      place[k] = out[k] ? POS(p, k) : POS(p, k) + LEN(p, k);
      SET_POS(p, k, out[k] ? 0 : -LEN(p, k));
      scale[k] = (float)reach[k] / LEN(p, k);
      while (scale[k] > MOST_SCALE) {
        scale[k] /= CHAIN;
        chain++;
        along = k;
      }
    }
    if (scale[0] >= 8 || scale[1] >= 8) /* rays, so far out and wide */
      return i;
    w->chain = chain;
    w->along = along;
    p->sx = floorf(scale[0] * 4096 + 0.99f);
    p->sy = floorf(scale[1] * 4096 + 0.99f);
    p->x = floorf(place[0] + 0.5f);
    p->y = floorf(place[1] + 0.5f);
    if (!as_child(p))
      return BAKE_TINTED;
  }
  return count;
}

/* Which of 4:3 (1, less `slack` at its sides, down to `bottom`) and the 16:9
 * window (2), from `left` to `right`, piece w of a picture at m touches. */
int bake_touch(const float *m, const BakePiece *w, float slack, float bottom,
               float left, float right) {
  const Sprite *p = &w->p;
  float x[4], y[4], sx = p->sx / 4096, sy = p->sy / 4096;
  for (int i = 0; i < w->chain; i++) {
    if (w->along)
      sy *= CHAIN;
    else
      sx *= CHAIN;
  }
  for (int i = 0; i < 4; i++) {
    float lx = p->x + sx * (p->cx + (i == 1 || i == 2 ? p->u : 0));
    float ly = p->y + sy * (p->cy + (i > 1 ? p->v : 0));
    x[i] = m[0] * lx + m[2] * ly + m[4];
    y[i] = m[1] * lx + m[3] * ly + m[5];
  }
  return overlaps(x, y, slack - 320, 320 - slack, -112, bottom, 0.02f) |
         overlaps(x, y, left, right, -112, 112, 0.02f) << 1;
}

int bake_sample(int handle, int track, int time, Sprite *out) {
  sample_at(&loaded[handle], track, time, out);
  return loaded[handle].bank;
}
