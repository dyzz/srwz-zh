/* Judges baked 16:9 frames for docs/battle-wide-re1/check_wide_picture.py: the
 * margins of a frame are composed in memory, over black and over grey, and
 * looked at along every line where the art can break. Knows nothing of the
 * rules that made the pieces. */
#pragma clang diagnostic ignored "-Wunused-function" /* of the rules, which only a bake asks */
#include "wide_play.c"

#define LINE43 320.0f
#define EDGE (2 * WIDE_HALF169)  /* 426.7: the screen's */
#define INNER 264
#define MW 163                   /* columns of a margin: INNER..INNER+MW */
#define MH 112                   /* and its rows: every other one of the screen's */
#define PLANES 2
#define INKS (3 * PLANES)
#define GREY 110                 /* the second ground */
#define LOW 72                   /* the message window lies below */
#define STEP 8.0f
#define REACH 8  /* units looked at on either side of a line */

/* Of a piece of an upright line: */
#define SHORT 4  /* a picture's own drawing may end this far short of its edge */
#define NEAR 5   /* a line is held against those this far from it */
#define ASIDE 28 /* and this far to either side lines are looked at that it is held against */
#define OVER 4.0f  /* how much more than beside it a row differs at a line that shows */
#define MOST 40.0f /* and what one row counts at most */
#define WORTH 100.0f /* the least that a run of rows is looked at for */

typedef struct {
  int handle, track, side;       /* side 0 1 2 3: left right top bottom as drawn; 4: the 4:3 border */
  int part;                      /* only a piece of the line is looked for */
  int disc, up, right;           /* the disc's own picture; which margin */
  int rows, steps, ridges, both; /* length seen; of it broken by a step, by a line, by a step over either ground */
  int other, on;                 /* the most a line beside it is broken; it goes on inside 4:3 */
  float x, y, much, thin, bare;  /* the middle, and the mean step; on how much of it a picture stops, see stops; of a front: see there */
  float score, beside, bulk;     /* of a piece: how clear; how clear the best beside it; see bulk_of */
} Break;

static float margin[MW * MH * INKS];
#define INSIDE 656 /* columns of what 4:3 shows, and a little more */
static float whole[INSIDE * MH * INKS];
static Transform seen_poses[4096];
static WideView check_view;
static const float *check_given; /* a view to see the frame by: zoom, shift, lift */
static int check_count;
int dropped;        /* a sequence's handle and one, for a fault made on purpose: */
u8 drop[1024];      /* these of its tracks show what the disc has */
static u8 bare[4096];

static void corners_of(int k, float *x, float *y) {
  const Sprite *p = &draws[k].img;
  for (int c = 0; c < 4; c++) {
    Vector v = {.v = {p->cx + (c & 1 ? p->u : 0), p->cy + (c & 2 ? p->v : 0), 0, 1}};
    transform_point((Matrix *)&seen_poses[k].world.m, &v);
    x[c] = v.v[0];
    y[c] = v.v[1];
  }
}

static int shown(int k) {
  const Sprite *p = &draws[k].img;
  return p->u && (bare[k] ? !(p->b & WIDE_HIDDEN) : WIDE_SHOWS(p));
}

static void compose(const Canvas *at, float *rgb) {
  int n = at->nx * at->ny;
  shot_clear(n);
  for (int i = 0; i < n; i++)
    for (int c = 0; c < INKS; c++)
      rgb[i * INKS + c] = c < 3 ? 0 : GREY;
  for (int k = 0; k < check_count; k++)
    if (shown(k))
      shot_paint(&scan_icons[k], &seen_poses[k], draws[k].bank, at, GS_RANGE, rgb);
}

static int pose_frame(const Inst *inst, int n) {
  check_count = collect(inst, n, 1);
  view_note(scan_bins, &check_view);
  if (check_given)
    check_view.zoom = check_given[0], check_view.shift = check_given[1], check_view.lift = check_given[2];
  for (int k = 0; k < check_count; k++) {
    Transform moved;
    bare[k] = inst[draws[k].inst].handle == dropped - 1 && draws[k].track < 1024 && drop[draws[k].track];
    seen_poses[k] = *placed(&moved, &scan_poses[k], &check_view);
    seen_poses[k].world.m.f[3][0] -= WIDE_CENTRE;
    seen_poses[k].world.m.f[3][1] -= WIDE_CENTRE;
  }
  return check_count;
}

/* What a frame draws, as a number: many sequences repeat others' frames. */
u64 frame_key(const Inst *inst, int n) {
  u64 h = 14695981039346656037ull;
  pose_frame(inst, n);
  for (int k = 0; k < check_count; k++) {
    if (!shown(k))
      continue;
    h = (h ^ draws[k].bank) * 1099511628211ull;
    const u32 *a = (const u32 *)&seen_poses[k].world, *b = (const u32 *)&draws[k].img;
    for (int i = 0; i < sizeof seen_poses[k].world / 4; i++)
      h = (h ^ a[i]) * 1099511628211ull;
    for (int i = 0; i < sizeof(Sprite) / 4; i++)
      h = (h ^ b[i]) * 1099511628211ull;
  }
  return h;
}

static float apart(const float *a, const float *b, int from) {
  float d = 0;
  for (int c = from; c < from + 3; c++)
    d = fmaxf(d, fabsf(a[c] - b[c]));
  return d;
}

/* Does a picture that hides the ground stop here, with nothing past it? However
 * busy it is, which drowns a step. */
static int stops(const float *const *q) {
  int on[2] = {0, 0}, off[2] = {0, 0};
  for (int k = 0; k < 2 * REACH; k++) {
    if (k == REACH - 1 || k == REACH)
      continue;
    float d = 0;
    for (int c = 0; c < 3; c++)
      d = fmaxf(d, fmaxf(fabsf(q[k][c]), fabsf(q[k][3 + c] - GREY)));
    off[k >= REACH] += d < 2;
    on[k >= REACH] += q[k][4] - q[k][1] < GREY / 4 && d > 24;
  }
  return (off[0] == REACH - 1 && on[1] >= REACH - 2) || (off[1] == REACH - 1 && on[0] >= REACH - 2);
}

/* Along the segment, in the picture at: how long it is seen, and how much of
 * it is broken. lo, hi: the columns to look at; every: of how many units one. */
static void along(const float *rgb, const Canvas *at, float x0, float y0, float x1, float y1,
                  float lo, float hi, int every, Break *out) {
  float dx = x1 - x0, dy = y1 - y0;
  int up = fabsf(dy) >= fabsf(dx), n = (int)fmaxf(fabsf(dx), fabsf(dy));
  float sum = 0, thin = 0;
  int seen = 0;
  out->rows = out->steps = out->ridges = out->both = 0;
  out->x = out->y = out->much = out->thin = out->bare = 0;
  out->up = up;
  for (int i = every / 2; i < n; i += every) {
    float t = (i + 0.5f) / n, x = x0 + dx * t, y = y0 + dy * t;
    const float *q[2 * REACH];
    float step[PLANES], line = 0;
    if (x < lo + (up ? 4 : 0) || x > hi - (up ? 4 : 1) || y < -108 || y > LOW - 4)
      continue;
    out->rows++;
    for (int k = 0; k < 2 * REACH; k++) { /* .. -2.5 -1.5 -.5 | .5 1.5 2.5 .. */
      float o = k - REACH + 0.5f;
      int cx = (int)((up ? x + o : x) - at->left), cy = (int)((up ? y : y + o) + 112) / 2;
      cx = cx < 0 ? 0 : cx >= at->nx ? at->nx - 1 : cx;
      cy = cy < 0 ? 0 : cy >= at->ny ? at->ny - 1 : cy;
      q[k] = rgb + INKS * (cy * at->nx + cx);
    }
    for (int p = 0; p < PLANES; p++) {
      int c = 3 * p;
      const float *low = q[REACH - 2], *high = q[REACH + 1];
      float near = 0, a = apart(low, high, c), l = 0;
      for (int k = 0; k < REACH - 2; k++) /* what the picture itself varies there */
        near = fmaxf(near, fmaxf(apart(q[k], low, c), apart(q[2 * REACH - 1 - k], high, c)));
      step[p] = a - 1.5f * near;
      for (int k = REACH - 1; k <= REACH; k++)
        l = fmaxf(l, fminf(apart(q[k], q[REACH - 3], c), apart(q[k], q[REACH + 2], c)));
      l -= a + 1.5f * near;
      line = p ? fminf(line, l) : l;
    }
    out->bare += stops(q);
    if (fmaxf(step[0], step[1]) > STEP) {
      out->steps++;
      sum += fmaxf(step[0], step[1]);
    }
    out->both += fminf(step[0], step[1]) > STEP;
    if (line > STEP / 2) {
      out->ridges++;
      thin += line;
    }
    if (fmaxf(step[0], step[1]) > STEP || line > STEP / 2) {
      out->x += x;
      out->y += y;
      seen++;
    }
  }
  if (out->ridges)
    out->thin = thin / out->ridges;
  if (out->steps)
    out->much = sum / out->steps;
  if (seen) {
    out->x /= seen;
    out->y /= seen;
  }
}

/* How much of a line beside it is broken: a picture may itself be made of such
 * steps, as an enlarged one is of its texels. */
static int beside(const float *rgb, const Canvas *at, float x0, float y0, float x1, float y1,
                  float lo, float hi) {
  int up = fabsf(y1 - y0) >= fabsf(x1 - x0), most = 0;
  for (int d = 4; d <= 28; d++)
    for (int sign = -1; sign <= 1; sign += 2) {
      float x = up ? d * sign : 0, y = up ? 0 : d * sign;
      Break by;
      along(rgb, at, x0 + x, y0 + y, x1 + x, y1 + y, lo, hi, 1, &by);
      most = by.steps + by.ridges > most ? by.steps + by.ridges : most;
    }
  return most;
}

/* Whether a flat line that is broken in the margin is broken in the same way
 * just inside the 4:3 border: then it is a line of the art. */
static int goes_on(const float *rgb, const Canvas *at, float x0, float y0, float x1, float y1,
                   int right, float border) {
  float slope = x1 == x0 ? 9 : (y1 - y0) / (x1 - x0), a = right ? border - 23 : border + 1, b = a + 22;
  Break in;
  if (fabsf(slope) > 1)
    return 0;
  along(rgb, at, a, y0 + slope * (a - x0), b, y0 + slope * (b - x0), a - 1, b + 2, 1, &in);
  return in.rows >= 8 && 5 * (in.steps + in.ridges) >= 2 * in.rows;
}

/* A line that is not there in the art: along it the colour changes from one
 * side to the other, and more than it does anywhere beside it. One row says
 * little, for the art changes as well; a run of rows does. */
typedef struct {
  int from, length, inside; /* of the run; the rows of it that count */
  float score, much, x, y;
} Run;

static float changes[1024][2 * ASIDE + 1]; /* by row and by line */
static float spots[1024][2];
static const float *inks[1024][2 * ASIDE + 2];

/* How the colour changes across the lines `far` to either side of a segment,
 * where they lie within lo..hi. Returns how many rows. */
static int across(const float *rgb, const Canvas *at, float x0, float y0, float x1, float y1,
                  float lo, float hi, int every, int far, int *up) {
  float dx = x1 - x0, dy = y1 - y0;
  int n = (int)fmaxf(fabsf(dx), fabsf(dy)), rows = 0;
  int pitch, slant;
  *up = fabsf(dy) >= fabsf(dx);
  pitch = *up ? 1 : 2; /* the canvas has every other row */
  slant = fminf(fabsf(dx), fabsf(dy)) > 2;
  for (int i = every / 2; i < n && rows < 1024; i += every) {
    float t = (i + 0.5f) / n, x = x0 + dx * t, y = y0 + dy * t;
    const float **q = inks[rows];
    if (x < lo || x > hi || y < -108 || y > LOW - 4)
      continue;
    for (int k = -far; k <= far + 1; k++) { /* .. -1.5 -.5 | .5 1.5 .. */
      float o = (k - 0.5f) * pitch;
      int cx = (int)floorf((*up ? x + o : x) - at->left), cy = (int)floorf(((*up ? y : y + o) + 112) / 2);
      q[k + far] = cx < 0 || cx >= at->nx || cy < 0 || cy >= at->ny ? 0 : rgb + INKS * (cy * at->nx + cx);
    }
    for (int k = 0; k <= 2 * far; k++) {
      const float *a = q[slant && k ? k - 1 : k], *b = q[k + 1];
      float least = a && b ? 1e9f : 0;
      for (int p = 0; p < PLANES && a && b; p++) { /* over either ground */
        float d = 0;
        for (int c = 3 * p; c < 3 * p + 3; c++)
          d = fmaxf(d, fabsf(a[c] - b[c]));
        least = fminf(least, d);
      }
      changes[rows][k] = least;
    }
    spots[rows][0] = x;
    spots[rows++][1] = y;
  }
  return rows;
}

/* The run along line k that stands out most from the lines within NEAR of it. */
static Run run_of(int rows, int k, int far, int every) {
  Run best = {0}, now = {0};
  int from = k - NEAR < 0 ? 0 : k - NEAR, to = k + NEAR > 2 * far ? 2 * far : k + NEAR;
  float sum = 0, all = 0;
  for (int r = 0; r < rows; r++) {
    float beside = 0, over;
    int n = 0;
    for (int j = from; j <= to; j++)
      if (abs(j - k) > 1) {
        beside += changes[r][j];
        n++;
      }
    over = fminf(changes[r][k] - (n ? beside / n : 0), MOST) - OVER;
    if (sum <= 0) {
      memset(&now, 0, sizeof now);
      sum = all = 0;
      now.from = r;
    }
    sum += over;
    all += over + OVER;
    now.length++;
    now.inside += over > 0;
    now.x += spots[r][0];
    now.y += spots[r][1];
    if (sum > best.score) {
      best = now;
      best.score = sum;
      best.much = all / now.length;
    }
  }
  if (best.length) {
    best.x /= best.length;
    best.y /= best.length;
  }
  best.length *= every;
  best.inside *= every;
  best.score *= every;
  return best;
}

/* How much one side of a run differs from the other, five columns of each. A
 * thin line of the art, which the edge of its picture follows, differs little. */
static float bulk_of(const Run *run, int k, int far, int every) {
  float sum = 0;
  int n = 0;
  for (int r = run->from; r < run->from + run->length / every; r++) {
    float least = 1e9f;
    for (int p = 0; p < PLANES; p++) {
      float most = 0;
      for (int c = 3 * p; c < 3 * p + 3; c++) {
        float a = 0, b = 0;
        int na = 0, nb = 0;
        for (int i = 2; i < 7; i++) {
          if (k - i >= 0 && inks[r][k - i]) {
            a += inks[r][k - i][c];
            na++;
          }
          if (k + 1 + i <= 2 * far + 1 && inks[r][k + 1 + i]) {
            b += inks[r][k + 1 + i][c];
            nb++;
          }
        }
        if (na && nb)
          most = fmaxf(most, fabsf(a / na - b / nb));
      }
      least = fminf(least, most);
    }
    sum += least;
    n++;
  }
  return n ? sum / n : 0;
}

/* The piece of an upright line that is most clearly broken. lo, hi: the columns to
 * look at; in, out: how far to either side of the line the break may lie; every:
 * of how many units one. beside: hold it against the lines further off, too: a
 * picture may itself be made of such steps, as an enlarged one is of texels. */
static void part_of(const float *rgb, const Canvas *at, float x0, float y0, float x1, float y1,
                  float lo, float hi, int in, int out_, int every, int beside, Break *out) {
  int far = beside ? ASIDE : NEAR + SHORT, up, which = 0;
  int rows = across(rgb, at, x0, y0, x1, y1, lo, hi, every, far, &up);
  Run best = {0};
  for (int k = far + in; k <= far + out_; k++) {
    Run run = run_of(rows, k, far, every);
    if (run.score > best.score) {
      best = run;
      which = k;
    }
  }
  out->ridges = out->both = out->other = out->bare = 0;
  out->rows = rows * every;
  out->steps = best.inside;
  out->score = best.score;
  out->much = best.much;
  out->thin = best.length ? (float)best.inside / best.length : 0;
  out->x = best.x + (up ? which - far : 0);
  out->y = best.y + (up ? 0 : 2 * (which - far));
  out->bulk = beside && best.length ? bulk_of(&best, which, far, every) : 0;
  out->beside = 0;
  for (int k = 0; k <= 2 * far && beside; k++)
    if (abs(k - which) > 3)
      out->beside = fmaxf(out->beside, run_of(rows, k, far, every).score);
}

static const u8 ENDS[4][2] = {{0, 2}, {1, 3}, {0, 1}, {2, 3}};

/* The part of a picture that has something drawn, from s0, t0 to s1, t1 of it: a
 * figure may stop well short of the edge of its picture, and as straight. */
typedef struct {
  u64 key;
  float s0, t0, s1, t1;
} Drawn;
static Drawn drawn_[8192];
static const Drawn *drawn_of(int k) {
  static const Drawn all = {0, 0, 0, 1, 1};
  const Icon *q = &scan_icons[k];
  const Sprite *p = &q->image;
  int light = (p->m[0] >> 2 & 3) == 2 && (p->m[0] >> 6 & 3) == 1; /* adds to the ground */
  int nu = abs((int)p->u), nv = abs((int)p->v), s0 = nu, s1 = -1, t0 = nv, t1 = -1;
  u64 key = 14695981039346656037ull;
  Texels from;
  Drawn *d;
  memset(&from, 0, sizeof from);
  if (p->b & B_SOLID || B_TRIANGLE(p->b) || !nu || !nv || !shot_source(q, draws[k].bank, &from))
    return &all;
  for (int i = 0; i < sizeof from / 4; i++)
    key = (key ^ ((const u32 *)&from)[i]) * 1099511628211ull;
  key = (key ^ (nu << 16 ^ nv << 4 ^ (p->m[0] & 255) << 1 ^ 1)) * 1099511628211ull;
  d = &drawn_[(key ^ key >> 32) & 8191];
  if (d->key == key)
    return d;
  for (int t = 0; t < nv; t++)
    for (int s = 0; s < nu; s++) {
      const u8 *c = shot_texel(&from, (s + 0.5f) / nu, (t + 0.5f) / nv);
      if (!c || ((p->m[0] >> 4 & 3) == 0 && c[3] < 6) || (light && c[0] < 8 && c[1] < 8 && c[2] < 8))
        continue;
      s0 = s < s0 ? s : s0; s1 = s > s1 ? s : s1;
      t0 = t < t0 ? t : t0; t1 = t > t1 ? t : t1;
    }
  *d = s1 < 0 ? all : (Drawn){0, (float)s0 / nu, (float)t0 / nv, (s1 + 1.0f) / nu, (t1 + 1.0f) / nv};
  d->key = key;
  return d;
}

static void drawn_corners(int k, float *x, float *y) {
  const Drawn *d = drawn_of(k);
  float ox[4], oy[4];
  corners_of(k, ox, oy);
  for (int c = 0; c < 4; c++) {
    float s = c & 1 ? d->s1 : d->s0, t = c & 2 ? d->t1 : d->t0;
    x[c] = ox[0] + s * (ox[1] - ox[0]) + t * (ox[2] - ox[0]);
    y[c] = oy[0] + s * (oy[1] - oy[0]) + t * (oy[2] - oy[0]);
  }
}

/* ---- What stands out in a margin whatever draws it. ---- */
static float sums[MH][MW + 1][INKS]; /* of a row, up to a column */
static void add_up(const float *rgb) {
  for (int y = 0; y < MH; y++)
    for (int x = 0; x < MW; x++)
      for (int c = 0; c < INKS; c++)
        sums[y][x + 1][c] = sums[y][x][c] + rgb[(y * MW + x) * INKS + c];
}
static float mean(int y, int x, int w, int c) { return (sums[y / 2][x + w][c] - sums[y / 2][x][c]) / w; }

#define TOP 6
#define ROWS (LOW + 112 - TOP)
#define BAR 0.75f  /* how much of the rows a bar takes, */
#define OPEN 0.4f  /* which may be few where white light lies over it, */
#define FULL 250
#define FRONT 0.6f /* and a front */
/* An upright bar, `w` wide, that is lighter or darker than what is beside it. */
static void bars(int right, Break *out) {
  static const int wide[] = {1, 2, 3, 4, 6, 8, 11, 15, 20, 26};
  const int all = ROWS / 2 * PLANES;
  memset(out, 0, sizeof *out);
  out->rows = all;
  for (int i = 0; i < (int)(sizeof wide / sizeof *wide); i++) {
    int w = wide[i], from = right ? LINE43 - INNER - 2 : 8, to = right ? MW - 8 - w : MW - (LINE43 - INNER) + 2 - w;
    for (int x = from; x < to; x++) {
      int n[2] = {0, 0}, left = all, white = 0;
      float sum = 0;
      for (int y = TOP; y < TOP + ROWS; y += 2, left -= PLANES) {
        int can = (n[0] > n[1] ? n[0] : n[1]) + left;
        if (can * out->rows <= out->steps * (all - white) || can < BAR * (all - white))
          break; /* neither the longest nor long enough any more */
        for (int p = 0; p < PLANES; p++) {
          float best = 0, dark = 255;
          for (int c = 3 * p; c < 3 * p + 3; c++) {
            float m = mean(y, x, w, c), a = m - mean(y, x - 5, 4, c), b = m - mean(y, x + w + 1, 4, c);
            float d = a > 0 && b > 0 ? fminf(a, b) : a < 0 && b < 0 ? fmaxf(a, b) : 0;
            best = fabsf(d) > fabsf(best) ? d : best;
            dark = fminf(dark, m);
          }
          white += dark > FULL && fabsf(best) <= 5;
          if (fabsf(best) > 5) {
            n[best > 0] += 1;
            sum += fabsf(best);
          }
        }
      }
      int rows = n[0] > n[1] ? n[0] : n[1];
      if (left == 0 && all - white >= OPEN * all && rows * out->rows > out->steps * (all - white)) {
        out->steps = rows;
        out->rows = all - white;
        out->other = w;
        out->x = (right ? INNER : -INNER - MW) + x + w / 2.0f;
        out->much = sum / (n[0] + n[1]);
      }
    }
  }
  out->side = 5;
}

/* The longest upright front: all along it, what is on one side is not on the
 * other. It may lean by a twelfth. */
#define FAR 9 /* columns to a side: six, three off */
static void fronts(int right, Break *out) {
  static float apart_at[MH][MW]; /* over both grounds, with its sign */
  int from = right ? LINE43 - INNER - 4 : FAR, to = right ? MW - FAR : MW - (LINE43 - INNER) + 4;
  memset(out, 0, sizeof *out);
  for (int y = TOP; y < TOP + ROWS; y += 2)
    for (int x = from; x < to; x++) {
      float least = 1e9f;
      for (int p = 0; p < PLANES; p++) {
        float d = 0;
        for (int c = 3 * p; c < 3 * p + 3; c++) {
          float v = mean(y, x - FAR, 6, c) - mean(y, x + FAR - 6, 6, c);
          d = fabsf(v) > fabsf(d) ? v : d;
        }
        least = fabsf(d) < fabsf(least) ? d : least;
      }
      apart_at[y / 2][x] = least;
    }
  for (int slant = -1; slant <= 1; slant++)
    for (int x = from; x < to; x++) {
      int run = 0, sign = 0, gap = 0;
      float sum = 0;
      for (int y = TOP; y < TOP + ROWS; y += 2) {
        if (run + (TOP + ROWS - y) / 2 < FRONT * (ROWS / 2))
          break; /* it cannot get long enough any more */
        int at = x + slant * (y - TOP - ROWS / 2) / 12;
        float d = at < from || at >= to ? 0 : apart_at[y / 2][at];
        int s = d > 24 ? 1 : d < -24 ? -1 : 0;
        if (s && (s == sign || !run)) {
          run++;
          gap = 0;
          sign = s;
          sum += fabsf(d);
        } else if (run && ++gap > 2) {
          run = 0;
          sum = 0;
        }
        if (run > out->steps) {
          out->steps = run;
          out->x = (right ? INNER : -INNER - MW) + at;
          out->y = y - 112 - run;
          out->much = sum / run;
          out->other = slant;
        }
      }
    }
  /* thin: how busy the picture is past it, to how busy it is before it. Art
   * goes on past its own edges, a picture that stops leaves a plain ground.
   * bare: how much more of the ground shows past it, 0 to 1. Light adds to the
   * ground and hides none of it. */
  if (out->steps >= FRONT * (ROWS / 2)) {
    float sum[2] = {0, 0}, bare[2] = {0, 0};
    int n[2] = {0, 0}, mid = (int)(out->x - (right ? INNER : -INNER - MW));
    for (int y = TOP; y < TOP + ROWS; y += 2) {
      int at = mid + out->other * (y - 112 - (int)out->y) / 12;
      for (int x = 1; x < MW; x++) {
        int far = right ? x - at : at - x;
        if (abs(far) < 5 || abs(far) > 40)
          continue;
        for (int c = 0; c < 3; c++)
          sum[far > 0] += fabsf(margin[(y / 2 * MW + x) * INKS + c] - margin[(y / 2 * MW + x - 1) * INKS + c]);
        bare[far > 0] += margin[(y / 2 * MW + x) * INKS + 4] - margin[(y / 2 * MW + x) * INKS + 1];
        n[far > 0]++;
      }
    }
    out->thin = n[0] && n[1] ? (sum[1] / n[1]) / (sum[0] / n[0] + 0.5f) : 9;
    out->bare = n[0] && n[1] ? (bare[1] / n[1] - bare[0] / n[0]) / GREY : 0;
  }
  out->rows = ROWS / 2;
  out->side = 6;
}

/* The breaks of one frame's margins at least `least` long, at most max. only:
 * the instances whose own pictures are looked at; for all of them (-1), what
 * stands out by itself and the 4:3 border too. */
int check_frame(const Inst *inst, int n, u64 only, int least, Break *out, int max) {
  int found = 0;
  pose_frame(inst, n);
  for (int s = 0; s < 2; s++) {
    Canvas at = {s ? INNER : -INNER - MW, MW, MW, MH, PLANES};
    float lo = s ? LINE43 - 3 : -EDGE, hi = s ? EDGE : -LINE43 + 3;
    float border = (s ? LINE43 : -LINE43) * check_view.zoom + check_view.shift;
    int any = 0;
    for (int k = 0; k < check_count && !any; k++) {
      float x[4], y[4];
      if (!shown(k) || !(only >> draws[k].inst & 1))
        continue;
      corners_of(k, x, y);
      for (int c = 0; c < 4; c++)
        any |= s ? x[c] > LINE43 - 8 : x[c] < 8 - LINE43; /* or up to it, and nothing past it */
    }
    if (!any)
      continue;
    compose(&at, margin);
    if (only == ~0ull) {
      add_up(margin);
      for (int k = 0; k < 2 && found < max; k++) {
        Break *b = &out[found];
        k ? fronts(s, b) : bars(s, b);
        b->handle = b->track = -1;
        b->part = 0;
        b->disc = b->up = 1;
        b->right = s;
        found += b->steps >= b->rows * (k ? FRONT : BAR);
      }
    }
    for (int k = -1; k < check_count; k++) {
      float x[4] = {border, border}, y[4] = {-112, 112};
      if (k < 0 ? only != ~0ull || fabsf(border) > EDGE - 4 : !shown(k) || !(only >> draws[k].inst & 1))
        continue;
      if (k >= 0)
        corners_of(k, x, y);
      for (int e = 0; e < (k < 0 ? 1 : 4) && found < max; e++) {
        int i = k < 0 ? 0 : ENDS[e][0], j = k < 0 ? 1 : ENDS[e][1];
        /* What only 16:9 shows may end short of the border. */
        int all = k < 0 || draws[k].img.b & WIDE_HIDDEN;
        float from = all ? at.left : lo, to = all ? at.left + MW : hi;
        Break *b = &out[found];
        if (s ? fmaxf(x[i], x[j]) < from : fminf(x[i], x[j]) > to)
          continue;
        along(margin, &at, x[i], y[i], x[j], y[j], from, to, 4, b);
        if (4 * (b->steps + b->ridges) < least / 2 && 4 * b->bare < least / 2)
          continue;
        along(margin, &at, x[i], y[i], x[j], y[j], from, to, 1, b);
        if (b->steps + b->ridges < least && b->bare < least)
          continue;
        b->handle = k < 0 ? -1 : inst[draws[k].inst].handle;
        b->track = k < 0 ? -1 : draws[k].track;
        b->side = k < 0 ? 4 : e;
        b->disc = k < 0 || !(draws[k].img.b & WIDE_HIDDEN);
        b->right = s;
        b->part = 0;
        b->score = b->beside = b->bulk = 0;
        b->on = goes_on(margin, &at, x[i], y[i], x[j], y[j], s, border);
        b->other = beside(margin, &at, x[i], y[i], x[j], y[j], from, to);
        found++;
      }
      /* The 4:3 border is upright, and so is what is cut at it, be it a hand
       * of a figure that is as high as the screen. A picture may lie on its side. */
      if (k >= 0)
        drawn_corners(k, x, y);
      for (int e = 0; e < (k < 0 ? 1 : 4) && found < max; e++) {
        int i = k < 0 ? 0 : ENDS[e][0], j = k < 0 ? 1 : ENDS[e][1];
        int own = k >= 0 && !(draws[k].img.b & WIDE_HIDDEN), in, out_;
        float from = own ? lo : at.left, to = own ? hi : at.left + MW;
        Break *b = &out[found];
        if (4 * fabsf(x[j] - x[i]) > fabsf(y[j] - y[i]) || (s ? fmaxf(x[i], x[j]) < from : fminf(x[i], x[j]) > to))
          continue;
        in = k < 0 || own ? -SHORT : -1;
        out_ = -in;
        if (k >= 0 && x[0] + x[1] + x[2] + x[3] > 2 * (x[i] + x[j]))
          in = -1; /* the picture lies to the right of its end */
        else if (k >= 0)
          out_ = 1;
        part_of(margin, &at, x[i], y[i], x[j], y[j], from, to, in, out_, 4, 0, b);
        if (b->score < WORTH / 3)
          continue;
        part_of(margin, &at, x[i], y[i], x[j], y[j], from, to, in, out_, 1, 1, b);
        /* 4:3 shows the disc's own up to its border, and what ends there. */
        if (b->score < WORTH || b->steps < least || (own && fabsf(b->x - check_view.shift) < LINE43 * check_view.zoom - 1.5f))
          continue;
        b->handle = k < 0 ? -1 : inst[draws[k].inst].handle;
        b->track = k < 0 ? -1 : draws[k].track;
        b->side = k < 0 ? 4 : e;
        b->part = b->up = 1;
        b->disc = k < 0 || own;
        b->right = s;
        b->on = 0;
        found++;
      }
    }
  }
  return found;
}

/* How large the hole is that the dropped tracks' pieces leave in a frame's margin just
 * outside the 4:3 border: the most rows in a row that change there by 24 over
 * either ground, and by how much. */
int check_hole(const Inst *inst, int n, int right, float *much) {
  static float full[MW * MH * INKS];
  Canvas at = {right ? INNER : -INNER - MW, MW, MW, MH, PLANES};
  int asked = dropped, best = 0, run = 0;
  float sum = 0;
  dropped = 0;
  pose_frame(inst, n);
  compose(&at, full);
  dropped = asked;
  pose_frame(inst, n);
  compose(&at, margin);
  *much = 0;
  for (int y = 0; y < (LOW + 112) / 2; y++) {
    float least = 1e9f;
    for (int p = 0; p < PLANES; p++) {
      float most = 0;
      for (int c = 3 * p; c < 3 * p + 3; c++) {
        float d = 0;
        for (int x = 4; x < 12; x++) {
          int at_ = (y * MW + (int)(right ? LINE43 - INNER + x : MW - (LINE43 - INNER) - x)) * INKS + c;
          d += full[at_] - margin[at_];
        }
        most = fmaxf(most, fabsf(d) / 8);
      }
      least = fminf(least, most);
    }
    if (least < 24) {
      run = 0;
      sum = 0;
      continue;
    }
    run++;
    sum += least;
    if (run > best) {
      best = run;
      *much = sum / run;
    }
  }
  return 2 * best;
}

static u64 last; /* the frame whole holds */
int check_start(void) { /* another file */
  memset(drawn_, 0, sizeof drawn_);
  last = 0;
  return sizeof(Break);
}

/* How much of a picture's end is broken where it lies inside the 4:3 window,
 * or -1 if none does here: there it is the disc's own look. rows: of how much.
 * part: of the piece that is, which may be all that is seen of the end. */
int check_inside(const Inst *inst, int n, int handle, int track, int side, int part, int *rows) {
  Canvas at = {-INSIDE / 2, INSIDE, INSIDE, MH, PLANES};
  int best = -1;
  u64 key = frame_key(inst, n);
  *rows = 0;
  for (int k = 0; k < check_count; k++) {
    float x[4], y[4];
    int i = ENDS[side][0], j = ENDS[side][1];
    Break b;
    if (!shown(k) || inst[draws[k].inst].handle != handle || draws[k].track != track)
      continue;
    part ? drawn_corners(k, x, y) : corners_of(k, x, y);
    if (!part && (fabsf(x[i]) > LINE43 - 8 || fabsf(x[j]) > LINE43 - 8 || fminf(y[i], y[j]) > LOW - 24 || fmaxf(y[i], y[j]) < -88))
      continue;
    if (key != last)
      compose(&at, whole);
    last = key;
    if (part) {
      part_of(whole, &at, x[i], y[i], x[j], y[j], 8 - LINE43, LINE43 - 8, -SHORT, SHORT, 1, 0, &b);
      if (b.rows < 24)
        continue;
      b.steps *= b.score >= 2 * WORTH;
    } else
      along(whole, &at, x[i], y[i], x[j], y[j], -LINE43, LINE43, 1, &b);
    if (b.steps + b.ridges > best) {
      best = b.steps + b.ridges;
      *rows = b.rows;
    }
  }
  return best;
}

/* ---- A chain, a rope, a rod whose end lies in a margin. Too slim for a line of
 * LEAST rows, and it stops as bluntly. ---- */
#define SLIM 14.0f /* units across at most, */
#define LONG 8.0f  /* and so many times as long */
typedef struct {
  int handle, track;
  float x, y, much;
} Slim;
static const float *spot(const float *rgb, const Canvas *at, float x, float y) {
  int cx = (int)(x - at->left), cy = (int)(y + 112) / 2;
  return cx < 0 || cx >= at->nx || cy < 0 || cy >= at->ny ? 0 : rgb + (cy * at->nx + cx) * INKS;
}
int slim_ends(const Inst *inst, int n, Slim *out, int max) {
  static float rgb[48 * MH * INKS];
  int found = 0;
  pose_frame(inst, n);
  for (int k = 0; k < check_count && found < max; k++) {
    float x[4], y[4];
    if (!shown(k) || draws[k].img.b & WIDE_HIDDEN)
      continue;
    drawn_corners(k, x, y);
    float a = hypotf(x[1] - x[0], y[1] - y[0]), b = hypotf(x[2] - x[0], y[2] - y[0]);
    int lies = a > b;
    if (fminf(a, b) > SLIM || fmaxf(a, b) < LONG * fmaxf(fminf(a, b), 6))
      continue;
    for (int e = 0; e < 2 && found < max; e++) {
      int i = lies ? e : 2 * e, j = i + (lies ? 2 : 1), p = lies ? 1 - e : 2 - 2 * e, q = p + (lies ? 2 : 1);
      float ex = (x[i] + x[j]) / 2, ey = (y[i] + y[j]) / 2, far = fmaxf(a, b);
      float dx = ((x[p] + x[q]) / 2 - ex) / far, dy = ((y[p] + y[q]) / 2 - ey) / far; /* inwards */
      if (fabsf(ex) < LINE43 || fabsf(ex) > EDGE - 12 || ex * dx > 0 || fabsf(dx) < 0.3f || ey < -106 || ey > LOW - 8)
        continue;
      Canvas at = {ex - 24, 48, 48, MH, PLANES};
      const float *past, *c;
      float much = 0;
      int solid = 0;
      shot_clear(48 * MH);
      for (int o = 0; o < 48 * MH * INKS; o++)
        rgb[o] = o % INKS < 3 ? 0 : GREY;
      shot_paint(&scan_icons[k], &seen_poses[k], draws[k].bank, &at, GS_RANGE, rgb);
      for (int o = 2; o <= 10; o++) /* it hides both grounds, up to its end */
        solid += (c = spot(rgb, &at, ex + dx * o, ey + dy * o)) && apart(c, c + 3, 0) < GREY / 4;
      if (solid < 3)
        continue;
      compose(&at, rgb);
      much = 1e9f;
      for (int o = 3; o <= 9; o += 3) { /* the next piece has dark lines, too: it goes on if any spot of it fits */
        float most = 0;
        if (!(past = spot(rgb, &at, ex - dx * o, ey - dy * o)))
          continue;
        for (int l = 2; l <= 10; l++)
          if ((c = spot(rgb, &at, ex + dx * l, ey + dy * l)))
            most = fmaxf(most, fmaxf(apart(c, past, 0), apart(c, past, 3)));
        much = fminf(much, apart(past, past + 3, 0) < GREY / 4 ? most * 2 / 3 : most);
      }
      if (much >= 40 && much < 1e9f)
        out[found++] = (Slim){inst[draws[k].inst].handle, draws[k].track, ex, ey, much};
    }
  }
  return found;
}

/* The whole of 16:9 above the message window, as means over cells of 8 by 8
 * units. view: how the frame is seen, zoom, shift and lift; given one, by that,
 * else that of its own note goes there. */
#define CW 107
#define CH 23
void frame_cells(const Inst *inst, int n, int given, float *view, u8 (*out)[3]) {
  static float rgb[2 * CW * MH * 3];
  Canvas at = {-EDGE, 2 * EDGE, 2 * CW, MH, 1};
  check_given = given ? view : 0;
  pose_frame(inst, n);
  check_given = 0;
  view[0] = check_view.zoom, view[1] = check_view.shift, view[2] = check_view.lift;
  shot_clear(2 * CW * MH);
  for (int i = 0; i < 2 * CW * MH * 3; i++)
    rgb[i] = GREY;
  for (int k = 0; k < check_count; k++)
    if (shown(k))
      shot_paint(&scan_icons[k], &seen_poses[k], draws[k].bank, &at, GS_RANGE, rgb);
  for (int y = 0; y < CH; y++)
    for (int x = 0; x < CW; x++)
      for (int c = 0; c < 3; c++) {
        float sum = 0;
        for (int i = 0; i < 8; i++)
          sum += rgb[((4 * y + i / 2) * 2 * CW + 2 * x + i % 2) * 3 + c];
        out[y * CW + x][c] = sum / 8;
      }
}

/* ---- What waits past the 4:3 border: scan_wide_waits.py. ---- */
#define PW 160 /* cells of 5.3 by 4 GS units */
#define PH 56
typedef struct {
  int inst, track, bank, inside, left, right, x0, x1, y0, y1, wide;
} Lone;

static float ground[PW * PH * 3], lone[PW * PH * 3], entire[PW * PH * 3];
static void paint_all(int but, float *rgb) {
  Canvas at = {-EDGE, 2 * EDGE, PW, PH, 1};
  shot_clear(PW * PH);
  for (int i = 0; i < PW * PH * 3; i++)
    rgb[i] = GREY;
  for (int k = 0; k < check_count; k++)
    if (but < 0 ? k == -1 - but : k != but && shown(k))
      shot_paint(&scan_icons[k], &seen_poses[k], draws[k].bank, &at, GS_RANGE, rgb);
}
static int differs(const float *a, const float *b, int i, int least) {
  return fabsf(a[3 * i] - b[3 * i]) > least || fabsf(a[3 * i + 1] - b[3 * i + 1]) > least ||
         fabsf(a[3 * i + 2] - b[3 * i + 2]) > least;
}
/* Those that show past the border and nowhere inside it, each drawn alone;
 * wide: only 16:9 shows it. */
int lone_pictures(const Inst *inst, int n, int least, Lone *out, int max) {
  int found = 0;
  pose_frame(inst, n);
  for (int i = 0; i < PW * PH * 3; i++)
    ground[i] = GREY;
  for (int k = 0; k < check_count && found < max; k++) {
    float x[4], y[4], far = 0;
    Lone q = {draws[k].inst, draws[k].track, draws[k].bank, 0, 0, 0, PW, 0, PH, 0, !!(draws[k].img.b & WIDE_HIDDEN)};
    if (!shown(k))
      continue;
    corners_of(k, x, y);
    for (int c = 0; c < 4; c++)
      far = fmaxf(far, fabsf(x[c]));
    if (far < LINE43 + 8)
      continue;
    paint_all(-1 - k, lone);
    for (int r = 0; r < PH * (LOW + 112) / 224; r++)
      for (int c = 0; c < PW; c++)
        if (differs(lone, ground, r * PW + c, 24)) {
          int side = c < 20 ? 0 : c >= PW - 20 ? 1 : 2;
          *(side == 2 ? &q.inside : side ? &q.right : &q.left) += 1;
          q.x0 = c < q.x0 ? c : q.x0, q.x1 = c >= q.x1 ? c + 1 : q.x1;
          q.y0 = r < q.y0 ? r : q.y0, q.y1 = r >= q.y1 ? r + 1 : q.y1;
        }
    if (!q.inside && q.left + q.right >= least)
      out[found++] = q;
  }
  return found;
}
/* Instance and track of all that a frame draws. */
int all_shown(const Inst *inst, int n, int (*out)[2], int max) {
  int found = 0;
  pose_frame(inst, n);
  for (int k = 0; k < check_count && found < max; k++)
    if (shown(k))
      out[found][0] = draws[k].inst, out[found++][1] = draws[k].track;
  return found;
}
/* All that a frame draws: how many cells each covers inside the 4:3 border and
 * past it, drawn alone, and its box in GS units from the middle. What shows only
 * through the alpha others left (ALPHA_1 C = Ad): what it adds to the frame. */
int all_apart(const Inst *inst, int n, float (*out)[8], int max) {
  int found = 0;
  pose_frame(inst, n);
  for (int i = 0; i < PW * PH * 3; i++)
    ground[i] = GREY;
  for (int k = 0; k < check_count && found < max; k++) {
    float x[4], y[4], *q = out[found];
    if (!shown(k))
      continue;
    corners_of(k, x, y);
    q[0] = draws[k].inst, q[1] = draws[k].track, q[2] = q[3] = 0;
    int through = (scan_icons[k].image.m[0] >> 4 & 3) == 1;
    q[4] = fminf(fminf(x[0], x[1]), fminf(x[2], x[3])), q[5] = fmaxf(fmaxf(x[0], x[1]), fmaxf(x[2], x[3]));
    q[6] = fminf(fminf(y[0], y[1]), fminf(y[2], y[3])), q[7] = fmaxf(fmaxf(y[0], y[1]), fmaxf(y[2], y[3]));
    found++;
    if (through)
      paint_all(check_count, entire);
    paint_all(through ? k : -1 - k, lone);
    for (int i = 0; i < PW * PH * (LOW + 112) / 224; i++)
      if (differs(lone, through ? entire : ground, i, 24))
        q[i % PW < 20 || i % PW >= PW - 20 ? 3 : 2]++;
  }
  return found;
}
/* How many cells of the picture change without one that lone_pictures found. */
int lone_seen(const Inst *inst, int n, int which, int track) {
  int seen = 0;
  pose_frame(inst, n);
  for (int k = 0; k < check_count; k++)
    if (draws[k].inst == which && draws[k].track == track && shown(k)) {
      paint_all(check_count, ground);
      paint_all(k, lone);
      for (int i = 0; i < PW * PH * (LOW + 112) / 224; i++)
        seen += differs(lone, ground, i, 16);
    }
  return seen;
}
