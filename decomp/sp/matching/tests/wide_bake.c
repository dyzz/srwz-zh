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
  float view[3]; /* WideView */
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

/* What a picture, laid at x, y, asks of its sides and what is seen of the
 * scene. ex, ey: its axes; ox, oy: its middle, on the GS plane. */
static void ask_sides(const WideShot *view, Icon *icon, Transform *t, const float *x, const float *y,
                      const float *ex, const float *ey, float ox, float oy, int backdrop, BakeSide *sides) {
  const Sprite *p = &icon->image;
  float det = ex[0] * ey[1] - ex[1] * ey[0], lo[2], hi[2], wx[4], wy[4], corner[4][2];
  wx[0] = wx[3] = WIDE_OUTER_LEFT(view);
  wx[1] = wx[2] = WIDE_OUTER_RIGHT(view);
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
      BakeSide *s = &sides[2 * k + side];
      float need = side ? hi[k] - (POS(p, k) + LEN(p, k)) : POS(p, k) - lo[k], bottom;
      s->need = need <= 0 ? 0 : need + 1 > MAX_REACH ? MAX_REACH : (int)need + 1;
      s->bottom = WIDE_HALFY;
      s->state = !s->need                          ? BAKE_FREE
                 : !hidden(x, y, k, side, &bottom) ? BAKE_SHOWN
                 : !backdrop                       ? BAKE_AWAY
                 : joined(view, p, x, y, k, side)  ? BAKE_JOINED
                 : backdrop != 2 && !(p->b & B_SOLID) &&
                         is_flank(x, y, k, s->need, LEN(p, k)) &&
                         !sole_edge(&wide_renderer, icon, t, x, y, k, side)
                     ? BAKE_KEEP
                     : BAKE_WANT;
      if (s->need && s->state != BAKE_SHOWN)
        s->bottom = bottom - WIDE_CENTRE;
      if (s->state == BAKE_WANT)
        s->state = bake_side(icon, t, x, y, k, side, backdrop,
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

/* A draw at both sizes: the full screen's, and what the same asks at 0.8. */
typedef struct {
  BakeDraw full;
  BakeSide side[4];
  float row[2][2], seen[2];
} BakeAsked;

/* Every picture of a frame, in drawing order; triangles and what has no size
 * get no answer. half: how far out the pictures must reach. small: the same
 * for the smaller scene of paired and split turns, which shows more, or 0.
 * own: leave out what is of another file than the first (its texture bank). */
static int frame_asks(const Inst *inst, int n, float face, float half, float small, int own, BakeAsked *out, int max) {
  WideShot view = play_view;
  int count = n > MAXINST ? 0 : collect(inst, n, face), found = 0;
  if (count > max)
    return -1;
  for (int q = 0; q < count; q++) {
    Draw *d = &draws[q];
    Transform t = d->pose;
    Icon icon;
    Sprite *p = &icon.image;
    BakeAsked *both = &out[found];
    BakeDraw *o = &both->full;
    float x[4], y[4], ox, oy, ex[2], ey[2], det;
    int backdrop;
    if (own && d->bank)
      continue;
    found++;
    memset(&icon, 0, sizeof icon);
    icon.image = d->img;
    icon.bank = d->bank;
    t.world.m.f[3][0] += WIDE_CENTRE;
    t.world.m.f[3][1] += WIDE_CENTRE;
    view.bin = &scan_bins[d->bin];
    footprint(&t, p->cx, p->cy, p->cx + p->u, p->cy + p->v, x, y);
    backdrop = crosses(p, x, y);
    memset(both, 0, sizeof *both);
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
    o->handle = inst[d->inst].handle;
    o->track = d->track;
    o->time = inst[d->inst].time;
    o->bin = d->bin;
    memcpy(o->view, &view.at, sizeof o->view);
    o->inst = d->inst;
    o->order = d->order;
    o->alpha = d->pose.world.rgba.v[3];
    o->m[0] = ex[0], o->m[1] = ey[0], o->m[2] = ex[1], o->m[3] = ey[1];
    o->m[4] = ox - WIDE_CENTRE, o->m[5] = oy - WIDE_CENTRE;
    for (int far = 0; far < (small ? 2 : 1); far++) {
      float *seen = far ? both->seen : o->seen;
      view.half = far ? small : half;
      seen[0] = WIDE_OUTER_LEFT(&view) - WIDE_CENTRE;
      seen[1] = WIDE_OUTER_RIGHT(&view) - WIDE_CENTRE;
    }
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
    view.half = half;
    ask_sides(&view, &icon, &t, x, y, ex, ey, ox, oy, backdrop, o->side);
    if (small) {
      view.half = small;
      memcpy(both->row, o->row, sizeof o->row);
      ask_sides(&view, &icon, &t, x, y, ex, ey, ox, oy, backdrop, both->side);
    }
  }
  return found;
}

/* The same for one size. */
float bake_half = WIDE_HALF169;
static BakeAsked frame_out[4096];
int bake_frame(const Inst *inst, int n, float face, BakeDraw *out, int max) {
  int count = frame_asks(inst, n, face, bake_half, 0, 0, frame_out, max < 4096 ? max : 4096);
  for (int i = 0; i < count; i++)
    out[i] = frame_out[i].full;
  return count;
}

/* What the frames of a file have asked so far, each once, and where each lies
 * by its bytes. */
static BakeAsked *asked;
static int *places, asked_room, asked_count;
static int same_asked(const BakeAsked *one) {
  unsigned long long h = 0, q[(sizeof *one + 7) / 8] = {0};
  int mask, at;
  if (asked_count * 2 >= asked_room) {
    asked_room = asked_room ? 2 * asked_room : 1 << 14;
    asked = realloc(asked, asked_room / 2 * sizeof *asked + sizeof *asked);
    places = realloc(places, asked_room * sizeof *places);
    memset(places, -1, asked_room * sizeof *places);
    for (int i = asked_count - 1, n = asked_count; i >= 0; i--) {
      asked_count = i; /* as if it came now */
      same_asked(&asked[i]);
      asked_count = n;
    }
  }
  mask = asked_room - 1;
  memcpy(q, one, sizeof *one);
  for (unsigned i = 0; i < sizeof q / sizeof *q; i++)
    h = (h ^ q[i]) * 0x9E3779B97F4A7C15u, h ^= h >> 32;
  for (at = h & mask; places[at] >= 0; at = (at + 1) & mask)
    if (!memcmp(&asked[places[at]], one, sizeof *one))
      return 1;
  places[at] = asked_count;
  return 0;
}
/* Add what a frame asks: see frame_asks. */
int bake_ask(const Inst *inst, int n, float half, float small, int own) {
  int count = frame_asks(inst, n, 1, half, small, own, frame_out, 4096);
  for (int i = 0; i < count; i++) {
    frame_out[i].full.inst = frame_out[i].full.order = 0; /* which part plays it says nothing */
    if (!same_asked(&frame_out[i]))
      asked[asked_count++] = frame_out[i];
  }
  return count;
}
/* All of that, where it lies until the next bake_ask, which starts anew. */
int bake_asked(BakeAsked **at) {
  int n = asked_count;
  *at = asked;
  asked_count = 0;
  if (places)
    memset(places, -1, asked_room * sizeof *places);
  return n;
}

/* The records sorted, each once: by its whole numbers, then by its bytes, as
 * numpy orders them. Returns how many are left in out. */
typedef struct {
  unsigned long long key;
  const BakeAsked *at;
} BakeOrder;
static int by_record(const void *a, const void *b) {
  const BakeOrder *p = a, *q = b;
  const int *x, *y;
  if (p->key != q->key)
    return p->key < q->key ? -1 : 1;
  x = &p->at->full.crosses, y = &q->at->full.crosses;
  for (; x < (const int *)p->at->full.m; x++, y++)
    if (*x != *y)
      return *x < *y ? -1 : 1;
  return memcmp(p->at->full.m, q->at->full.m, (const char *)(p->at + 1) - (const char *)p->at->full.m);
}
int bake_once(const BakeAsked *in, int n, BakeAsked *out) {
  BakeOrder *order = malloc(n * sizeof *order + 1);
  int left = 0;
  for (int i = 0; i < n; i++) {
    const BakeDraw *d = &in[i].full;
    order[i].key = (unsigned long long)d->handle << 44 | (unsigned long long)d->track << 24 | (unsigned)d->time;
    order[i].at = &in[i];
  }
  qsort(order, n, sizeof *order, by_record);
  for (int i = 0; i < n; i++)
    if (!i || by_record(&order[i - 1], &order[i]))
      out[left++] = *order[i].at;
  free(order);
  return left;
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
int bake_copies(Sprite *p, int n) {
  for (int i = 0; i < n; i++)
    if (!bake_copy(&p[i]))
      return 0;
  return 1;
}

/* The pieces that carry sprite `from` on past side out[0] of X and out[1] of Y
 * (-1: not past that axis). kind and inset hold all four sides. A held side
 * reaches reach[k] units in one piece, a mirrored one copies[k] units in
 * copies, the last of which may end early. Returns how many. */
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
      plan.reach[k][side] = unit > 0 ? copies[k] : 0;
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

/* The pieces past the sides `place` for each kind of clock: `clock` is one of
 * the kind, group which answer it has, needs how many lines have to go past
 * each side, most how many pieces it may have. answers: of each group and side
 * {kind, inset}, or -1; first: a clock of each group. Mirrored copies are
 * whole ones, or no more than needed. stats: tinted ramps, too many pieces.
 * Returns how many pieces there are; count: of each kind. */
enum { MOST_COPIES = 12, REPEATS = 500, ROOM = 64 };
int bake_kinds(const Sprite *s, int bank, const int *place, const int (*answers)[4][2], const int *first, int kinds,
               const int *clock, const int *group, const int (*needs)[4], const int *most, int whole, BakePiece *out,
               int *count, int *stats) {
  BakePiece *to = out;
  for (int i = 0; i < kinds; i++) {
    const int(*a)[2] = answers[group[i]];
    const Sprite *q = &s[first[group[i]]];
    Sprite from = s[clock[i]];
    int kind[4], inset[4], reach[2] = {0, 0}, copies[2] = {0, 0}, n;
    from.x = from.y = 0;
    from.sx = from.sy = from.rot = 0;
    for (int k = 0; k < 4; k++) {
      kind[k] = a[k][0] < 0 ? EDGE_HOLD : a[k][0];
      inset[k] = a[k][0] < 0 ? 0 : a[k][1];
    }
    for (int axis = 0; axis < 2; axis++) {
      int k = 2 * axis + place[axis], need = needs[i][k], unit;
      if (place[axis] < 0 || a[k][0] < 0)
        continue;
      reach[axis] = need < 2040 ? need : 2040;
      if (B_MODE(q->b) == 1 && (q->b & B_REPEAT(axis)) && !(q->b & B_SOLID) && reach[axis] > REPEATS)
        reach[axis] = REPEATS;
      unit = LEN(q, axis) - inset[2 * axis] - inset[2 * axis + 1] - 1;
      if (kind[k] == EDGE_MIRROR && unit > 0) {
        n = (need + unit - 1) / unit;
        n = n < MOST_COPIES ? n : MOST_COPIES;
        copies[axis] = whole || need > n * unit ? n * unit : need;
      }
    }
    n = bake_pieces(&from, bank, place, kind, inset, reach, copies, to, ROOM);
    if (n < 0)
      stats[n == BAKE_FULL]++;
    n = n < 0 ? 0 : n < most[i] ? n : most[i];
    count[i] = n;
    to += n;
  }
  return to - out;
}

/* What the frames say of each side of a picture, by majority: {kind, inset},
 * or -1, for each group of clocks and side. sure: whatever those say that
 * would keep the side. */
void bake_decide(const BakeAsked *r, int n, const int *group, int groups, int sure, int (*out)[4][2]) {
  typedef struct { int kind, inset, n; } Vote;
  int *next = malloc((n + groups + 1) * sizeof *next), *head = next + n; /* the records of a group, in turn */
  Vote *votes = malloc((n + 1) * sizeof *votes);
  for (int g = 0; g < groups; g++)
    head[g] = -1;
  for (int i = n - 1; i >= 0; i--) {
    int g = group[r[i].full.time];
    next[i] = head[g];
    head[g] = i;
  }
  for (int g = 0; g < groups; g++)
    for (int k = 0; k < 4; k++) {
      int want = 0, keep = 0, rays = 0, kinds = 0, best = 0, mirrored = 0, at = -1;
      out[g][k][0] = out[g][k][1] = -1;
      for (int i = head[g]; i >= 0; i = next[i]) {
        const BakeSide *q = &r[i].full.side[k];
        int j = 0;
        keep += q->state == BAKE_KEEP;
        if (q->state != BAKE_WANT)
          continue;
        want++;
        rays += q->kind == BAKE_RAYS;
        while (j < kinds && (votes[j].kind != q->kind || votes[j].inset != q->inset))
          j++;
        if (j == kinds)
          votes[kinds++] = (Vote){q->kind, q->inset, 0};
        votes[j].n++;
      }
      /* A ray's end is a cut one wherever it hangs, seen as such or not. */
      if (!want || (keep > want && !sure && 2 * rays <= want))
        continue;
      for (int j = 1; j < kinds; j++)
        best = votes[j].n > votes[best].n ? j : best;
      for (int j = 0; j < kinds; j++)
        if (votes[j].kind == EDGE_MIRROR && votes[j].inset <= votes[best].inset + 2) {
          mirrored += votes[j].n;
          if (at < 0 || votes[j].n > votes[at].n || (votes[j].n == votes[at].n && votes[j].inset > votes[at].inset))
            at = j;
        }
      /* An uneven line is held only while it is too dim to tell. */
      if (votes[best].kind == EDGE_HOLD && 20 * mirrored >= want)
        best = at;
      out[g][k][0] = votes[best].kind;
      out[g][k][1] = votes[best].inset;
    }
  free(votes);
  free(next);
}

/* The records with what a paired or split turn needs besides: see
 * bake_wide_pieces.widen. first: bake_decide's answers for the full screen. */
void bake_widen(BakeAsked *r, int n, const int *group, int groups, const int (*first)[4][2], int away) {
  char(*open)[4] = malloc(groups * sizeof *open + 1);
  int row[2] = {0, 0};
  memset(open, 1, groups * sizeof *open);
  for (int i = 0; i < n; i++)
    for (int k = 0; k < 4; k++) {
      int state = r[i].full.side[k].state;
      open[group[r[i].full.time]][k] &= state == BAKE_FREE || state == BAKE_SHOWN || (away && state == BAKE_AWAY);
    }
  for (int i = 0; i < n; i++) {
    int g = group[r[i].full.time];
    for (int k = 0; k < 4; k++) {
      BakeSide *q = &r[i].full.side[k];
      const BakeSide *far = &r[i].side[k];
      if (open[g][k]) {
        *q = *far;
        continue;
      }
      q->need = far->need;
      q->sight = far->sight > q->sight ? far->sight : q->sight;
      if (q->state == BAKE_FREE && far->state == BAKE_WANT && first[g][k][0] >= 0) {
        q->state = BAKE_WANT;
        q->kind = first[g][k][0];
        q->inset = first[g][k][1];
      }
    }
    for (int k = 0; k < 2; k++)
      row[k] |= r[i].full.row[k][0] || r[i].full.row[k][1];
  }
  for (int i = 0; i < n; i++)
    for (int k = 0; k < 2; k++)
      if (!row[k])
        memcpy(r[i].full.row[k], r[i].row[k], sizeof r[i].row[k]);
  free(open);
}

/* The corners of piece w of a picture at m, from the middle. */
static void piece_corners(const float *m, const BakePiece *w, float *x, float *y) {
  const Sprite *p = &w->p;
  float sx = p->sx / 4096, sy = p->sy / 4096;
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
}

/* Whether a corner of it lies further out than `most` in such a view: enlarged
 * by view[0], then moved by the others. */
static int strays(const float *x, const float *y, const float *view, float most) {
  for (int i = 0; i < 4; i++)
    if (fabsf(x[i] * view[0] + view[1]) > most || fabsf(y[i] * view[0] + view[2]) > most)
      return 1;
  return 0;
}
int bake_strays(const float *m, const BakePiece *w, const float *view, float most) {
  float x[4], y[4];
  piece_corners(m, w, x, y);
  return strays(x, y, view, most);
}

#define TOUCH_SLACK 16 /* 4:3's window is taken this much narrower on both sides */
/* What the pieces past some sides of a picture go by. */
typedef struct {
  int n;               /* clocks */
  const int *at;       /* the records of clock t: at[t] to at[t + 1] */
  const BakeAsked *r;
  const int (*state)[2][4]; /* 1 << BakeSide.state of a side and INWARD, full and small */
  const int *kind;     /* of each clock: its row in first and count, or -1 */
  const int *first, *count;
  const BakePiece *pieces;
  const u8 *how;       /* of each clock: 1 a side goes on in rays, 2 it folds */
  int side[2], over;   /* -1: none; no matter whether 4:3 shows it at the left */
  float most;          /* the GS's range */
} BakeLay;
int bake_lay_size(void) { return sizeof(BakeLay); }
enum { INWARD = 1 << 7, FEW = 8 }; /* uses of a picture that go on, for each that shows its edge */

/* The pieces in `roles` tracks: the first of every clock, the second, ...
 * For each track and clock which (from 1; the last before where there is
 * none) and show: 1, 0, or -1 where it is all the same. gone: clocks where a
 * nearer piece had to go, and so must this; shut: as it is after the first
 * track. lost: clocks where a side goes on, but the first piece would show in
 * 4:3's part. Returns how many go on in sight, but out of the GS's range;
 * *stray: whether any is out of it at all. */
int bake_tried(const BakeLay *q, int roles, u8 *gone, u8 *shut, u8 *lost, int *which, int *show, int *stray) {
  int missed = 0, sides = (q->side[0] >= 0) + (q->side[1] >= 0);
  *stray = 0;
  for (int role = 0; role < roles; role++, which += q->n, show += q->n) {
    int last = 0, cut = sides == 1;
    for (int t = 0; t < q->n && sides == 2; t++)
      cut |= gone[t];
    for (int t = 0; t < q->n; t++) {
      const BakePiece *w;
      int told[2][2] = {{0, 0}, {0, 0}}, k = q->kind[t], out = 0, full, goes, stays;
      which[t] = last;
      show[t] = 0;
      if (k < 0 || role >= q->count[k])
        continue;
      which[t] = last = q->first[k] + role + 1;
      show[t] = -1;
      w = &q->pieces[last - 1];
      for (int i = q->at[t]; i < q->at[t + 1]; i++) {
        const BakeAsked *r = &q->r[i];
        float x[4], y[4], low = 112;
        for (int j = 0; j < 2; j++)
          if (q->side[j] >= 0 && r->full.side[q->side[j]].bottom < low)
            low = r->full.side[q->side[j]].bottom;
        piece_corners(r->full.m, w, x, y);
        out |= strays(x, y, r->full.view, q->most);
        for (int small = 0; small < 2; small++) {
          const float *seen = small ? r->seen : r->full.seen;
          int in43, state = 0;
          if (small && !seen[0] && !seen[1])
            continue;
          in43 = overlaps(x, y, TOUCH_SLACK - 320, 320 - TOUCH_SLACK, -112, low, 0.02f);
          if (!in43 && !overlaps(x, y, seen[0], seen[1], -112, 112, 0.02f))
            continue; /* nothing of it is in sight here */
          for (int j = 0; j < 2; j++)
            state |= q->side[j] >= 0 ? q->state[i][small][q->side[j]] : 0;
          if (q->how[t] & 1)
            state &= ~(1 << BAKE_KEEP | 1 << BAKE_AWAY);
          if (q->over && (!q->side[0] || !q->side[1]))
            in43 = 0;
          if (in43 && lost && !role && (state & 1 << BAKE_WANT))
            lost[t] = 1;
          /* One that starts within the picture shows there unasked. */
          told[small][in43 || (state & (1 << BAKE_SHOWN | 1 << BAKE_JOINED | 1 << BAKE_AWAY | 1 << BAKE_KEEP | INWARD)) ||
                      ((q->how[t] & 2) && !(state & 1 << BAKE_WANT))]++;
        }
      }
      full = !told[0][0] && !told[0][1]; /* else what only 0.8 shows */
      goes = told[full][0], stays = told[full][1];
      if (out) {
        *stray = 1;
        missed += goes > FEW * stays;
        show[t] = 0;
      } else if (cut && gone[t]) {
        show[t] = 0;
      } else if (goes > FEW * stays) {
        /* The few parts that show this edge in 4:3 as well must not leave the
         * many others without it. */
        show[t] = 1;
      } else if (stays) {
        show[t] = 0;
        if (cut)
          gone[t] = 1;
      }
    }
    if (!role && shut)
      memcpy(shut, gone, q->n);
  }
  return missed;
}

/* The tracks of records that come in order: {track, first, end, what they ask:
 * 1 anything, 2 the picture moves}. Returns how many there are. */
int bake_tracks(const BakeAsked *r, int n, int (*out)[4]) {
  int made = 0;
  for (int i = 0; i < n; i++) {
    const BakeDraw *d = &r[i].full;
    int asks = d->moved ? 3 : 0;
    for (int k = 0; k < 4; k++)
      asks |= d->side[k].state == BAKE_WANT || r[i].side[k].state == BAKE_WANT || d->row[k >> 1][k & 1] != 0 ||
              r[i].row[k >> 1][k & 1] != 0;
    if (!made || out[made - 1][0] != d->track) {
      int *q = out[made++];
      q[0] = d->track, q[1] = i, q[3] = 0;
    }
    out[made - 1][2] = i + 1;
    out[made - 1][3] |= asks;
  }
  return made;
}

/* A copy of a track's records, which come clock by clock, as a case has them.
 * over: its left side goes on wherever it ends; masked: nothing is folded off;
 * fan: rays, not mirrored copies. plain: what the full screen asks; near: the
 * clocks (length of them) where no frame asks anything of a side at 0.8. */
void bake_ready(const BakeAsked *in, int n, int length, int over, int masked, int fan, BakeAsked *out,
                BakeSide (*plain)[4], unsigned char (*near)[4], int *at) {
  int t = 0;
  memset(near, n && in[0].seen[1] != 0, 4 * length);
  for (int i = 0; i < n; i++) {
    BakeAsked *r = &out[i];
    *r = in[i];
    for (; t <= r->full.time; t++)
      at[t] = i;
    for (int k = 0; k < 4; k++) {
      BakeSide *q = &r->full.side[k], *far = &r->side[k];
      if (over && !k && (q->state == BAKE_SHOWN || q->state == BAKE_AWAY))
        q->state = BAKE_WANT;
      if (masked && q->kind == EDGE_MIRROR)
        q->inset = 0;
      if (fan && q->kind == EDGE_MIRROR)
        q->kind = BAKE_RAYS;
      if (fan && far->kind == EDGE_MIRROR)
        far->kind = BAKE_RAYS;
      near[r->full.time][k] &= far->state < BAKE_CLEAR;
    }
    memcpy(plain[i], r->full.side, sizeof plain[i]);
  }
  for (; t <= length; t++)
    at[t] = n;
}

/* INWARD for the sides of a picture beside 4:3 that look at its middle: a ray
 * that goes on there would show where 4:3 has none. side: of each record. */
void bake_states(const Sprite *s, const BakeAsked *r, int n, const BakeSide (*plain)[4], int (*out)[2][4]) {
  for (int i = 0; i < n; i++) {
    const Sprite *p = &s[r[i].full.time];
    const float *m = r[i].full.m;
    for (int k = 0; k < 4; k++) {
      double c[2] = {p->cx + p->u / 2.0, p->cy + p->v / 2.0}, x, y;
      int inward;
      c[k >> 1] = k >> 1 ? p->cy + (k & 1 ? p->v : 0) : p->cx + (k & 1 ? p->u : 0);
      x = c[0] * m[0] + c[1] * m[2] + m[4];
      y = c[0] * m[1] + c[1] * m[3] + m[5];
      inward = (x * m[2 * (k >> 1)] + y * m[2 * (k >> 1) + 1]) * (k & 1 ? 1 : -1) < 0 ? INWARD : 0;
      for (int small = 0; small < 2; small++) {
        int state = small ? r[i].full.side[k].state : plain[i][k].state;
        out[i][small][k] = 1 << state | (state == BAKE_AWAY ? inward : 0);
      }
    }
  }
}

/* For each clock, how often to halve what goes past side k: see
 * Picture.halved. far: what each record asks; need: what goes there at each
 * clock, 0 if nothing; group: of clocks with the same answer. */
void bake_halved(const Sprite *s, const BakeAsked *r, int recs, const int *far, const int *need, const int *group,
                 int n, int k, float range, int *out) {
  int *least = calloc(2 * n + 1, sizeof *least), *most = least + n;
  int axis = k >> 1, end = k & 1, from = 0, low = 0, high = 11;
  for (int t = 0; t < n; t++)
    most[t] = 11;
  for (int i = 0; i < recs; i++) {
    int t = r[i].full.time, a = 0, z = 0, fits = 0;
    const float *m = r[i].full.m;
    const Sprite *p = &s[t];
    if (!need[t])
      continue;
    for (int times = 0; times < 11; times++) {
      int go = need[t] >> times, enough = go >= (far[i] > 1 ? far[i] : 1);
      double box[2][2] = {{p->cx, p->cy}, {p->cx + p->u, p->cy + p->v}}, big = 0;
      if (enough)
        z = times;
      if (fits)
        continue;
      if (enough)
        a = times;
      box[end][axis] += end ? go : -go;
      for (int c = 0; c < 4; c++) {
        double x = box[c >> 1][0], y = box[c & 1][1];
        big = fmax(big, fmax(fabs(x * m[0] + y * m[2] + m[4]), fabs(x * m[1] + y * m[3] + m[5])));
      }
      fits = big <= range;
    }
    least[t] = a > least[t] ? a : least[t];
    most[t] = z < most[t] ? z : most[t];
  }
  for (int t = 0; t <= n; t++) { /* a change takes a key */
    if (t == n || (t && (group[t] != group[t - 1] || (low > least[t] ? low : least[t]) > (high < most[t] ? high : most[t])))) {
      for (; from < t; from++)
        out[from] = low;
      low = 0, high = 11;
    }
    if (t < n) {
      low = low > least[t] ? low : least[t];
      high = high < most[t] ? high : most[t];
    }
  }
  free(least);
}

/* The sprite of a track at each of its first n clocks. Returns its bank. */
int bake_samples(int handle, int track, int n, Sprite *out) {
  for (int t = 0; t < n; t++)
    sample_at(&loaded[handle], track, t, &out[t]);
  return loaded[handle].bank;
}
