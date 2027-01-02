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
  int oblique;                   /* diagonal stencil: 1 or -1 (short); -2: GS coordinate wrap */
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

/* Diagnose a tiny mark at the display edge on the same grid as shot_frame.
 * Keep every other layer, including the ones behind the suspect sprite. */
int edge_without(const Inst *inst, int n, int which, int track, const float *bg, float *out) {
  return paint_frame(inst, n, 1, 1, EDGE, 640, 224, bg, out, GS_RANGE, which, track);
}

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
    if (!check_given)
      spread(&draws[k].img, &seen_poses[k]);
  }
  return check_count;
}

/* For equal script bytes and different HUD rules. play_keeps holds the
 * depths the two discs disagree on. Use the same test as paint_frame,
 * including low opacity fills and those behind the dialogue. */
int frame_uses_fill(const Inst *inst, int n) {
  int count = collect(inst, n, 1);
  WideView view = frame_view();
  for (int k = 0; k < count; k++) {
    Transform moved;
    Sprite *p = &draws[k].img;
    if (p->u && WIDE_SHOWS(p) && spread_by(p, placed(&moved, &scan_poses[k], &view)))
      return 1;
  }
  return 0;
}

/* The fills a frame has that the squeeze leaves as they are while an end of
 * theirs is on the screen: handle, track, where that end is and where the
 * script has it. What reaches past both sides is as good either way. */
int spread_fills(const Inst *inst, int n, float (*out)[4], int max) {
  int found = 0;
  pose_frame(inst, n);
  for (int k = 0; k < check_count && found < max; k++) {
    float x[4], y[4];
    if (!shown(k) || !spread_by(&draws[k].img, &seen_poses[k]) || draws[k].pose.world.rgba.v[3] * 128 < 8)
      continue;
    corners_of(k, x, y);
    float ends[2] = {fminf(fminf(x[0], x[1]), fminf(x[2], x[3])), fmaxf(fmaxf(x[0], x[1]), fmaxf(x[2], x[3]))};
    if (fminf(fminf(y[0], y[1]), fminf(y[2], y[3])) > LOW || fmaxf(fmaxf(y[0], y[1]), fmaxf(y[2], y[3])) < -112 ||
        ends[1] <= -EDGE || ends[0] >= EDGE)
      continue;
    for (int right = 0; right < 2 && found < max; right++)
      if (fabsf(ends[right]) < EDGE && fabsf(ends[right]) >= 16) { /* 4 units off, or more */
        out[found][0] = inst[draws[k].inst].handle;
        out[found][1] = draws[k].track;
        out[found][2] = ends[right];
        out[found++][3] = 0.75f * ends[right];
      }
  }
  return found;
}

static const u8 ENDS[4][2] = {{0, 2}, {1, 3}, {0, 1}, {2, 3}};

static float apart(const float *a, const float *b, int from) {
  float d = 0;
  for (int c = from; c < from + 3; c++)
    d = fmaxf(d, fabsf(a[c] - b[c]));
  return d;
}

/* Is there paint of picture k at a place on the screen? */
static int paint_at(int k, const Texels *source, const float *x, const float *y, float px, float py) {
  float ex = x[1] - x[0], ey = y[1] - y[0], fx = x[2] - x[0], fy = y[2] - y[0], det = ex * fy - ey * fx;
  float s = ((px - x[0]) * fy - (py - y[0]) * fx) / det, t = ((py - y[0]) * ex - (px - x[0]) * ey) / det;
  if (!(fabsf(det) > 1e-6f) || s < 0 || s >= 1 || t < 0 || t >= 1)
    return 0;
  const u8 *c = shot_texel(source, s, t);
  return c && c[3] >= 64;
}

/* Where the disc's own art is at its end, whatever colours it lies among: a
 * picture that hides what is behind it has paint up to an end of its texture,
 * and nothing takes it up on the other side. An end is looked at in SPOTS
 * places. handle, track, end, then the places that 4:3 shows and that only a
 * margin shows, a bit each, the mean step there as composed, its x and how
 * many rows that is. And for the picture as a whole, end -1: of 8 by 8 places
 * with paint how many 4:3 shows, how many a margin does, how far from the
 * middle they reach, the mean x, and the area of one; only
 * of a drawing with firm outlines.
 * deep: a large picture may lie askew, its drawing may stop a few lines
 * before the end of the texture, and what lies just within the 4:3 border
 * counts as outside, where a television of the time did not show it. */
#define SPOTS 16
#define SAFE 308
typedef struct {
  int handle, track, end, inside, outside;
  float much, x, rows;
} Raw;
int raw_ends(const Inst *inst, int n, Raw *out, int max, int deep) {
  static float side[2][MW * MH * INKS];
  static Texels sources[4096];
  static u8 opaque[4096];
  static float cx[4096][4], cy[4096][4];
  Canvas at[2] = {{-INNER - MW, MW, MW, MH, PLANES}, {INNER, MW, MW, MH, PLANES}};
  int found = 0, painted = 0;
  float line = deep ? SAFE : LINE43, into = deep ? 9 : 3;
  pose_frame(inst, n);
  for (int k = 0; k < check_count; k++) {
    const Sprite *p = &draws[k].img;
    opaque[k] = 0;
    if (!shown(k) || p->b & B_SOLID || (p->m[0] & 255) != 68 || draws[k].pose.world.rgba.v[3] < 0.5f)
      continue; /* 68: (Cs - Cd) * As + Cd */
    corners_of(k, cx[k], cy[k]);
    opaque[k] = shot_source(&scan_icons[k], draws[k].bank, &sources[k]) != 0;
  }
  for (int k = 0; k < check_count; k++) {
    const float *x = cx[k], *y = cy[k];
    float far = 0, near = 1e9f, area;
    int in = 0, past = 0, firm = 0, seen = 0;
    float where = 0, reach = 0;
    if (!opaque[k] || draws[k].img.b & WIDE_HIDDEN)
      continue;
    for (int c = 0; c < 4; c++) {
      far = fmaxf(far, fabsf(x[c]));
      near = fminf(near, x[c]);
    }
    for (int j = 0; j < 64; j++) {
      float s = (j % 8 + 0.5f) / 8, r = (j / 8 + 0.5f) / 8;
      float px = x[0] + (x[1] - x[0]) * s + (x[2] - x[0]) * r, py = y[0] + (y[1] - y[0]) * s + (y[2] - y[0]) * r;
      const u8 *c = shot_texel(&sources[k], s, r);
      seen += c && c[3] >= 8;
      firm += c && c[3] >= 120;
      if (!c || c[3] < 64 || fabsf(px) > EDGE || py < -108 || py > LOW - 4)
        continue;
      in += fabsf(px) < LINE43;
      past += fabsf(px) >= LINE43;
      where += px;
      reach = fmaxf(reach, fabsf(px));
    }
    area = fabsf((x[1] - x[0]) * (y[2] - y[0]) - (y[1] - y[0]) * (x[2] - x[0])) / 64;
    if ((in || past) && 10 * firm >= 9 * seen && found < max) /* no smoke, no glow */
      out[found++] = (Raw){inst[draws[k].inst].handle, draws[k].track, -1, in, past, reach, where / (in + past), area};
    if (far <= line)
      continue;
    for (int e = 0; e < 4 && found < max; e++) {
      int i = ENDS[e][0], j = ENDS[e][1], o = 3 - i, count = 0; /* o: across from i */
      float dx = x[j] - x[i], dy = y[j] - y[i], long_ = hypotf(dx, dy), nx, ny, sum = 0, mid = 0;
      Raw r = {.handle = inst[draws[k].inst].handle, .track = draws[k].track, .end = e};
      if (long_ < 12 || (deep && long_ >= 60 ? 1.2f : 4) * fabsf(dx) > fabsf(dy)) /* what was cut for 4:3 ends upright, however the picture lies */
        continue;
      nx = dy / long_, ny = -dx / long_; /* outward */
      if (nx * (x[o] - x[i]) + ny * (y[o] - y[i]) > 0)
        nx = -nx, ny = -ny;
      for (int q = 0; q < SPOTS; q++) {
        float f = (q + 0.5f) / SPOTS, px = x[i] + dx * f, py = y[i] + dy * f, s, t_;
        const u8 *c = 0;
        int taken = 0;
        for (float d = 0.5f; d < (deep ? 7 : 1) && !(c && c[3] >= 64); d += 2) {
          float edge = deep ? d / fmaxf(8, e < 2 ? draws[k].img.u : draws[k].img.v) : 0.01f;
          s = e < 2 ? (e ? 1 - edge : edge) : f, t_ = e < 2 ? f : (e == 3 ? 1 - edge : edge);
          c = shot_texel(&sources[k], s, t_);
        }
        if (!c || c[3] < 64 || py < -106 || py > LOW - 6 || fabsf(px) > EDGE - 5)
          continue;
        if (fabsf(px) < (deep ? SAFE : LINE43 - 2)) {
          r.inside |= 1 << q;
          continue;
        }
        if (fabsf(fabsf(px) - LINE43) < 2)
          continue;
        for (int m = 0; m < check_count && !taken; m++)
          if (m != k && opaque[m])
            taken = (paint_at(m, &sources[m], cx[m], cy[m], px + 3 * nx, py + 3 * ny) &&
                     !paint_at(m, &sources[m], cx[m], cy[m], px - 12 * nx, py - 12 * ny)) || /* goes on from it */
                    (m > k && paint_at(m, &sources[m], cx[m], cy[m], px - 2 * nx, py - 2 * ny)); /* before it */
        if (taken)
          continue;
        for (; painted < 2; painted++)
          compose(&at[painted], side[painted]);
        const Canvas *w = &at[px > 0];
        const float *rgb = side[px > 0];
        int ax = (int)(px - into * nx - w->left), ay = (int)(py - into * ny + 112) / 2;
        int bx = (int)(px + 3 * nx - w->left), by = (int)(py + 3 * ny + 112) / 2;
        if (ax < 0 || ax >= MW || bx < 0 || bx >= MW || ay < 0 || ay >= MH || by < 0 || by >= MH)
          continue;
        r.outside |= 1 << q;
        sum += apart(rgb + INKS * (ay * MW + ax), rgb + INKS * (by * MW + bx), 0);
        mid += px;
        count++;
      }
      if (!r.inside && !r.outside)
        continue;
      r.much = count ? sum / count : 0;
      r.x = count ? mid / count : 0;
      r.rows = long_ / SPOTS;
      out[found++] = r;
    }
  }
  return found;
}

/* The pieces of what is drawn in each firm picture that lies across the 4:3
 * border: paint that hangs together, on a grid of ISLE by ISLE places. handle,
 * track, which picture of the sheets, which piece of it, its places in 4:3 and
 * in the margins, and the middle and the area of the latter. */
#define ISLE 64
typedef struct {
  int handle, track, art, piece, inside, outside;
  float x, y, area;
} Isle;
int isles(const Inst *inst, int n, Isle *out, int max) {
  static short piece[ISLE * ISLE], todo[ISLE * ISLE];
  int found = 0;
  pose_frame(inst, n);
  for (int k = 0; k < check_count; k++) {
    const Sprite *own = &draws[k].img;
    float x[4], y[4], least = 1e9f, most = -1e9f;
    int seen = 0, hard = 0, pieces = 0, first = found;
    Texels from;
    if (!shown(k) || own->b & B_SOLID || (own->m[0] & 255) != 68 || draws[k].pose.world.rgba.v[3] < 0.5f)
      continue;
    corners_of(k, x, y);
    for (int c = 0; c < 4; c++)
      least = fminf(least, x[c]), most = fmaxf(most, x[c]);
    if (least >= LINE43 || most <= -LINE43 || (least > -LINE43 && most < LINE43) || !shot_source(&scan_icons[k], draws[k].bank, &from))
      continue;
    for (int j = 0; j < ISLE * ISLE; j++) {
      const u8 *c = shot_texel(&from, (j % ISLE + 0.5f) / ISLE, (j / ISLE + 0.5f) / ISLE);
      piece[j] = c && c[3] >= 64 ? -1 : 0;
      seen += c && c[3] >= 8;
      hard += c && c[3] >= 120;
    }
    if (10 * hard < 9 * seen)
      continue;
    float area = fabsf((x[1] - x[0]) * (y[2] - y[0]) - (y[1] - y[0]) * (x[2] - x[0])) / (ISLE * ISLE);
    for (int j = 0; j < ISLE * ISLE && found < max; j++) {
      int count = 0;
      Isle q = {inst[draws[k].inst].handle, draws[k].track,
                (((own->du & 511) * 512 + (own->dv & 511)) * 64 + (own->m[3] & 63)) & 0x7fffffff, ++pieces, 0, 0, 0, 0, 0};
      if (piece[j] >= 0) {
        pieces--;
        continue;
      }
      piece[j] = pieces, todo[count++] = j;
      while (count) {
        int at = todo[--count], u = at % ISLE, v = at / ISLE;
        float s = (u + 0.5f) / ISLE, r = (v + 0.5f) / ISLE;
        float px = x[0] + (x[1] - x[0]) * s + (x[2] - x[0]) * r, py = y[0] + (y[1] - y[0]) * s + (y[2] - y[0]) * r;
        if (fabsf(px) < LINE43 && fabsf(py) < 112)
          q.inside++;
        else if (fabsf(px) < EDGE && py > -112 && py < LOW)
          q.outside++, q.x += px, q.y += py;
        for (int b = -1; b < 2; b++)
          for (int a = -1; a < 2; a++)
            if (u + a >= 0 && u + a < ISLE && v + b >= 0 && v + b < ISLE && piece[at + b * ISLE + a] < 0)
              piece[at + b * ISLE + a] = pieces, todo[count++] = at + b * ISLE + a;
      }
      if (q.outside)
        q.x /= q.outside, q.y /= q.outside;
      q.area = q.outside * area;
      out[found++] = q;
    }
    if (found - first < 2) /* all one piece */
      found = first;
  }
  return found;
}

/* Where each picture with firm outlines has paint, in 8 by 8 places of its
 * texture, a bit each: those that 4:3 shows, and those that only a margin
 * does. Its paint's box on the screen, clipped to what 16:9 shows; and wide: how
 * much of its margin part lies under what is drawn later, of 64. */
typedef struct {
  int handle, track, covered, paint;
  unsigned long long inside, outside;
  float x0, x1, y0, y1;
  int art;       /* which picture of the sheets */
  float thick;   /* its paint over its longer side: a limb, or a backdrop */
  float top[2];  /* how high it comes past the 4:3 border, left and right */
  float long_;   /* its longer side */
  int goes[2];   /* whether another takes it up just past its left and right end */
  float tip[2];  /* how high its left and right end are; -112: over the top */
} Place;
int firm_places(const Inst *inst, int n, Place *out, int max) {
  static Texels sources[4096];
  static u8 firm[4096];
  static float cx[4096][4], cy[4096][4];
  int found = 0;
  pose_frame(inst, n);
  for (int k = 0; k < check_count; k++) {
    const Sprite *p = &draws[k].img;
    firm[k] = 0;
    if (!shown(k) || p->b & B_SOLID || (p->m[0] & 255) != 68 || draws[k].pose.world.rgba.v[3] < 0.5f)
      continue;
    corners_of(k, cx[k], cy[k]);
    firm[k] = shot_source(&scan_icons[k], draws[k].bank, &sources[k]) != 0;
  }
  for (int k = 0; k < check_count && found < max; k++) {
    const float *x = cx[k], *y = cy[k];
    const Sprite *own = &draws[k].img;
    Place q = {inst[draws[k].inst].handle, draws[k].track, 0, 0, 0, 0, 1e9f, -1e9f, 1e9f, -1e9f,
               (((own->du & 511) * 512 + (own->dv & 511)) * 64 + (own->m[3] & 63)) & 0x7fffffff, 0, {1e9f, 1e9f}, 0, {0, 0}, {0, 0}};
    int seen = 0, hard = 0;
    if (!firm[k])
      continue;
    for (int j = 0; j < 64; j++) {
      float s = (j % 8 + 0.5f) / 8, r = (j / 8 + 0.5f) / 8;
      float px = x[0] + (x[1] - x[0]) * s + (x[2] - x[0]) * r, py = y[0] + (y[1] - y[0]) * s + (y[2] - y[0]) * r;
      const u8 *c = shot_texel(&sources[k], s, r);
      seen += c && c[3] >= 8;
      hard += c && c[3] >= 120;
      if (!c || c[3] < 64)
        continue;
      q.paint++;
      if (fabsf(px) > EDGE || py < -112 || py > 112)
        continue;
      if (fabsf(px) < LINE43)
        q.inside |= 1ull << j;
      else {
        q.outside |= 1ull << j;
        for (int o = k + 1; o < check_count; o++)
          if (firm[o] && paint_at(o, &sources[o], cx[o], cy[o], px, py)) {
            q.covered++;
            break;
          }
      }
    }
    /* A chain is thinner than such a place. */
    int fine = fmaxf(fmaxf(fabsf(x[0]), fabsf(x[1])), fmaxf(fabsf(x[2]), fabsf(x[3]))) > LINE43 ? 40 : 8;
    for (int j = 0; j < fine * fine; j++) {
      float s = (j % fine + 0.5f) / fine, r = (j / fine + 0.5f) / fine;
      const u8 *c = shot_texel(&sources[k], s, r);
      if (!c || c[3] < 64)
        continue;
      float px = fmaxf(-EDGE, fminf(EDGE, x[0] + (x[1] - x[0]) * s + (x[2] - x[0]) * r));
      float py = fmaxf(-112, fminf(112, y[0] + (y[1] - y[0]) * s + (y[2] - y[0]) * r));
      q.x0 = fminf(q.x0, px), q.x1 = fmaxf(q.x1, px), q.y0 = fminf(q.y0, py), q.y1 = fmaxf(q.y1, py);
      if (px == q.x0)
        q.tip[0] = py;
      if (px == q.x1)
        q.tip[1] = py;
      if (fabsf(px) > LINE43)
        q.top[px > 0] = fminf(q.top[px > 0], py);
    }
    {
      float a = hypotf(x[1] - x[0], y[1] - y[0]), b = hypotf(x[2] - x[0], y[2] - y[0]);
      q.thick = fabsf((x[1] - x[0]) * (y[2] - y[0]) - (x[2] - x[0]) * (y[1] - y[0])) * q.paint / 64 / fmaxf(1, fmaxf(a, b));
      q.long_ = fmaxf(a, b);
    }
    for (int side = 0; side < 2 && q.x0 <= q.x1; side++) {
      float at = side ? q.x1 : q.x0;
      if (fabsf(at) < LINE43 || fabsf(at) > EDGE - 4)
        continue;
      for (int o = 0; o < check_count && !q.goes[side]; o++)
        for (int j = 0; j < 33 && o != k && firm[o]; j++) {
          float far = 6 + 4 * (j / 11), turn = (j % 11 - 5) * 0.35f;
          if (fabsf(turn) > 1.1f) { /* straight up or down: a piece of the same only, for the outermost spot is not the end of it */
            if (draws[o].inst != draws[k].inst)
              continue;
            far *= 4;
          }
          if (paint_at(o, &sources[o], cx[o], cy[o], at + (side ? far : -far) * cosf(turn), q.tip[side] + far * sinf(turn))) {
            q.goes[side] = 1;
            break;
          }
        }
    }
    if (q.x0 <= q.x1 && 10 * hard >= 9 * seen) /* no smoke, no glow */
      out[found++] = q;
  }
  return found;
}

/* Where the paint inside a texture breaks along one upright line: a drawing cut
 * there for 4:3, with another part of the sheet or nothing next to it. Only
 * lines that a margin shows, and that the finished picture has too: none that
 * another picture or a flash hides. handle, track,
 * 1 for the right, the texel column, how many rows of the screen and its x. */
typedef struct {
  int handle, track, right, column;
  float rows, x;
} Seam;
int seam_ends(const Inst *inst, int n, Seam *out, int max) {
  static Texels sources[4096];
  static u8 opaque[4096];
  static float cx[4096][4], cy[4096][4];
  static float side[2][MW * MH * INKS];
  Canvas at[2] = {{-INNER - MW, MW, MW, MH, PLANES}, {INNER, MW, MW, MH, PLANES}};
  enum { ROWS = 96 };
  int found = 0, painted = 0;
  pose_frame(inst, n);
  for (int k = 0; k < check_count; k++) {
    opaque[k] = 0;
    if (!shown(k) || draws[k].img.b & (B_SOLID | WIDE_HIDDEN) || (draws[k].img.m[0] & 255) != 68 ||
        draws[k].pose.world.rgba.v[3] < 0.5f)
      continue;
    corners_of(k, cx[k], cy[k]);
    opaque[k] = shot_source(&scan_icons[k], draws[k].bank, &sources[k]) != 0;
  }
  for (int k = 0; k < check_count; k++) {
    const float *x = cx[k], *y = cy[k];
    int wide = abs(draws[k].img.u);
    float tall = hypotf(x[2] - x[0], y[2] - y[0]) / ROWS;
    if (!opaque[k] || wide < 24 || tall * ROWS < 60 || 8 * fabsf(x[2] - x[0]) > fabsf(y[2] - y[0]))
      continue;
    for (int right = 0; right < 2; right++) {
      Seam best = {inst[draws[k].inst].handle, draws[k].track, right, -1, 0, 0};
      for (int c = 8; c < wide - 8; c++) {
        float s = (float)c / wide, mid = x[0] + (x[1] - x[0]) * s + (x[2] - x[0]) / 2;
        int run = 0, miss = 0;
        if ((right ? mid : -mid) < LINE43 + 2 || fabsf(mid) > EDGE - 5)
          continue;
        for (int q = 0; q < ROWS; q++) {
          float t = (q + 0.5f) / ROWS, px = x[0] + (x[1] - x[0]) * s + (x[2] - x[0]) * t;
          float py = y[0] + (y[1] - y[0]) * s + (y[2] - y[0]) * t, a[2][3];
          const u8 *l = shot_texel(&sources[k], s - 0.5f / wide, t), *r = shot_texel(&sources[k], s + 0.5f / wide, t);
          int step = l && r && py > -106 && py < LOW - 6 && (l[3] >= 64 || r[3] >= 64);
          if (step && l[3] >= 64 && r[3] >= 64) {
            for (int i = 0; i < 3; i++)
              a[0][i] = l[i], a[1][i] = r[i];
            step = apart(a[0], a[1], 0) >= 60;
          }
          for (int m = k + 1; m < check_count && step; m++)
            step = !opaque[m] || !paint_at(m, &sources[m], cx[m], cy[m], px, py);
          if (step) {
            for (; painted < 2; painted++)
              compose(&at[painted], side[painted]);
            int i = (int)floorf(px - at[right].left), j = (int)(py + 112) / 2;
            step = i >= 2 && i < MW - 2 && j >= 0 && j < MH &&
                   apart(side[right] + INKS * (j * MW + i - 2), side[right] + INKS * (j * MW + i + 2), 0) >= 24;
          }
          if (step)
            run += miss + 1, miss = 0;
          else if (++miss > 4)
            run = miss = 0;
          if (run * tall > best.rows)
            best.rows = run * tall, best.column = c, best.x = mid;
        }
      }
      if (best.rows >= 60 && found < max)
        out[found++] = best;
    }
  }
  return found;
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

/* Quick rejection for flash_edges on the clocks between regular samples.
 * This is a bound, not another verdict. Any candidate goes through the
 * ordinary full composition and the same test as the regular samples. */
static int bright_border(int right) {
  Canvas at = {right ? INNER : -INNER - MW, MW, MW, MH, PLANES};
  float x = (right ? LINE43 : -LINE43) * check_view.zoom + check_view.shift;
  if (fabsf(x) > EDGE - 4 || x < at.left + 4 || x > at.left + MW - 4)
    return 0;
  /* along() compares these two samples and subtracts non-negative terms.
   * Its contrast sum cannot exceed the sum of their raw differences. */
  int lo = (int)(x - 1.5f - at.left), hi = (int)(x + 1.5f - at.left);
  for (int y = 0; y < MH; y++)
    for (int j = lo; j <= hi; j++) {
      int p = y * MW + j;
      shot_alpha[p] = 128;
      shot_depth[p] = -1e9f;
      for (int c = 0; c < INKS; c++)
        margin[p * INKS + c] = c < 3 ? 0 : GREY;
    }
  for (int k = 0; k < check_count; k++)
    if (shown(k))
      shot_columns(&scan_icons[k], &seen_poses[k], draws[k].bank, &at, GS_RANGE, margin, lo, hi);
  float total = 0;
  for (int y = 0; y < MH; y++) {
    const float *a = margin + INKS * (y * MW + lo), *b = margin + INKS * (y * MW + hi);
    total += 2 * fmaxf(apart(a, b, 0), apart(a, b, 3)); /* two rows per sample */
  }
  return total >= 3500; /* less than 36 * 100, allowing for float rounding */
}

/* One pass lays down coverage, another uses destination alpha for colour.
 * Either rectangle can clip the brush stroke. Only large, oblique sides
 * can expose this kind of corner without being an upright edge. */
static int stencil_edge(int k, float dx, float dy) {
  int mode = draws[k].img.m[0];
  return (mode == 0x43 || ((mode >> 4) & 3) == 1)
         && fminf(fabsf(dx), fabsf(dy)) >= 48 && fmaxf(fabsf(dx), fabsf(dy)) >= 120;
}

/* A whole speed line can be outside the window when just one end
 * passes the signed GS range. The strip between the encoded vertices
 * is then on the screen again. It has no edge in the unwrapped pose. */
static int wraps_across(int k, const float *x) {
  if (draws[k].img.m[0] != 0x48)
    return 0;
  float lo = fminf(fminf(x[0], x[1]), fminf(x[2], x[3]));
  float hi = fmaxf(fmaxf(x[0], x[1]), fmaxf(x[2], x[3]));
  return (lo > EDGE && lo < GS_RANGE / 2 && hi >= GS_RANGE / 2) ||
         (hi < -EDGE && hi >= -GS_RANGE / 2 && lo < -GS_RANGE / 2);
}

/* A common TRI camera can already show a whole streak through 4:3.
 * Do not report it once per role and terrain. Compare the unwrapped
 * corners AND the effect of omitting the same sprite in 4:3. An entry
 * in the margin alone is not a crossing in the original. */
static int shared_wrap(const Inst *inst, int n, int k, const float *control) {
  if ((draws[k].img.b & WIDE_OTHER) || check_view.zoom != 1 ||
      check_view.shift != 0 || check_view.lift != 0 || check_given || dropped)
    return 0;
  static float plain[320 * MH * 3], absent[320 * MH * 3];
  const float bg[3] = {0, 0, 0};
  int index = draws[k].inst, track = draws[k].track;
  float x[4], y[4];
  corners_of(k, x, y);
  int count = paint_frame(inst, n, 1, 0, EDGE, 320, MH, bg, plain, GS_RANGE, -1, -1);
  int same = k < count && draws[k].inst == index && draws[k].track == track;
  if (same) {
    const Sprite *p = &draws[k].img;
    for (int c = 0; c < 4; c++) {
      Vector v = {.v = {p->cx + (c & 1 ? p->u : 0), p->cy + (c & 2 ? p->v : 0), 0, 1}};
      transform_point((Matrix *)&draws[k].pose.world.m, &v);
      if (fabsf(x[c] - v.v[0]) > 0.01f || fabsf(y[c] - v.v[1]) > 0.01f)
        same = 0;
    }
  }
  if (same)
    paint_frame(inst, n, 1, 0, EDGE, 320, MH, bg, absent, GS_RANGE, index, track);
  pose_frame(inst, n);
  if (!same)
    return 0;
  /* The two renderings have the same grid here. Outside these columns
   * only the wide background exists. Allow a few boundary samples to
   * change with float rounding of the transform relative to the GS origin. */
  int lo = 320, hi = -1, centre = 0, changed = 0;
  for (int y = 0; y < (LOW + 112) / 2; y++) {
    for (int x = 40; x < 280; x++) {
      int i = y * 320 + x;
      float a = apart(whole + i * INKS, control + i * INKS, 0);
      float b = apart(plain + i * 3, absent + i * 3, 0);
      if (a < 32 && b < 32)
        continue;
      for (int ch = 0; ch < 3; ch++) {
        float wide = whole[i * INKS + ch] - control[i * INKS + ch];
        float old = plain[i * 3 + ch] - absent[i * 3 + ch];
        if (fabsf(wide - old) > 8) {
          changed++;
          break;
        }
      }
      if (b >= 32) {
        centre++;
        if (x < lo)
          lo = x;
        if (x > hi)
          hi = x;
      }
    }
  }
  return centre >= 96 && hi - lo >= 120 && changed <= 4;
}

static int visible_wrap(const Inst *inst, int n, u64 only, int k, int handle, int right, Break *out) {
  /* Require an actual effect in a margin as well as a broad crossing.
   * This also excludes strips masked by a later layer. */
  static float control[320 * MH * INKS];
  Canvas at = {-EDGE, 2 * EDGE, 320, MH, PLANES};
  compose(&at, whole);
  int u = draws[k].img.u;
  draws[k].img.u = 0;
  compose(&at, control);
  draws[k].img.u = u;
  int x0 = 320, x1 = -1, outer = 0, pixels = 0;
  float peak = 0;
  for (int y = 0; y < (LOW + 112) / 2; y++)
    for (int x = 0; x < 320; x++) {
      int i = (y * 320 + x) * INKS;
      float d = apart(whole + i, control + i, 0);
      if (d < 32)
        continue;
      pixels++;
      if (x < 40 || x >= 280)
        outer++;
      if (x < x0)
        x0 = x;
      if (x > x1)
        x1 = x;
      peak = fmaxf(peak, d);
    }
  if (outer < 32 || pixels < 128 || x1 - x0 < 160 || peak < 96)
    return 0;
  /* For a TRI member playing under a common camera, compare the
   * borrowed layer with its original projection. Keep all reports for
   * standalone weapons, including their own one-clock speed lines. */
  if (only != ~(u64)0 && shared_wrap(inst, n, k, control))
    return 0;
  *out = (Break){.handle = handle, .track = draws[k].track, .right = right, .oblique = -2,
                 .steps = x1 - x0 + 1, .much = peak, .x = right ? EDGE : -EDGE};
  return 1;
}

int may_flash(const Inst *inst, int n, u64 only) {
  int sides = 0;
  pose_frame(inst, n);
  for (int k = 0; k < check_count; k++) {
    float x[4], y[4];
    if (!shown(k) || !(only >> draws[k].inst & 1))
      continue;
    corners_of(k, x, y);
    if (wraps_across(k, x))
      return 1;
    for (int e = 0; e < 4; e++) {
      int i = ENDS[e][0], j = ENDS[e][1];
      float dx = x[j] - x[i], dy = y[j] - y[i];
      if (stencil_edge(k, dx, dy) && fminf(y[i], y[j]) <= LOW && fmaxf(y[i], y[j]) >= -108
          && fmaxf(fabsf(x[i]), fabsf(x[j])) >= LINE43 - 2)
        return 1;
      if (fabsf(dy) < 149 || fabsf(dx) > fabsf(dy))
        continue;
      /* An upright line with 150 samples in -108..68 must cross y=0. */
      float mid = fabsf(x[i] - y[i] * (dx / dy));
      if (mid >= INNER - 2 && mid <= EDGE + 2)
        return 1;
    }
    drawn_corners(k, x, y);
    for (int e = 0; e < 4; e++) {
      int i = ENDS[e][0], j = ENDS[e][1];
      float dx = x[j] - x[i], dy = y[j] - y[i];
      float top = fmaxf(-109, fminf(y[i], y[j])), low = fminf(LOW - 3, fmaxf(y[i], y[j]));
      if (4 * fabsf(dx) > fabsf(dy) || low - top < 46)
        continue;
      float a = x[i] + (top - y[i]) * (dx / dy), b = x[i] + (low - y[i]) * (dx / dy);
      float lo = fminf(a, b), hi = fmaxf(a, b);
      sides |= lo <= 1 - INNER && hi >= -INNER - MW - 1;
      sides |= (hi >= INNER - 1 && lo <= INNER + MW + 1) << 1;
    }
    if (sides == 3)
      return 1;
  }
  return only == ~0ull && (bright_border(0) || bright_border(1));
}

/* Only a wide layer reaching the bottom can be a backdrop. */
static int backdrop(int right) {
  for (int k = 0; k < check_count; k++) {
    if (!shown(k))
      continue;
    float x[4], y[4];
    corners_of(k, x, y);
    float lo = x[0], hi = x[0], bottom = y[0];
    for (int c = 1; c < 4; c++) {
      lo = fminf(lo, x[c]);
      hi = fmaxf(hi, x[c]);
      bottom = fmaxf(bottom, y[c]);
    }
    if (hi - lo >= 540 && bottom > 60 && (right ? hi >= 330 : lo <= -330))
      return 1;
  }
  return 0;
}

/* The unpainted ground agrees with black and grey on their respective
 * passes. Do not mistake a painted dark or translucent streak for it. */
static int gap_is_clear(const float *p) {
  for (int c = 0; c < 3; c++)
    if (fabsf(p[c]) >= 1 || fabsf(p[3 + c] - GREY) >= 1)
      return 0;
  return 1;
}

/* Tilted backdrops can leave a wedge at the bottom. Trace the contour
 * back into 4:3: sometimes two sloping layers meet inside that window.
 * Ignore the vertical sides of sprites and level horizontal mattes. */
static int short_corner(int right, const float *rgb, Break *b) {
  int count = 0, peak = 0, tail = 0, bare = 0, above = 0, down = 0;
  for (int i = 0; i < 40; i++) {
    int x = right ? MW - 3 - 4 * i : 2 + 4 * i;
    const float *end = rgb + ((MH - 1) * MW + x) * INKS;
    int gap = 0;
    while (gap <= 48 && gap_is_clear(end - gap * MW * INKS))
      gap++;
    if ((!i && (gap < 6 || gap > 44)) || gap > 48 || (i && abs(gap - tail) > 2))
      return 0;
    if (gap) {
      if (gap > peak)
        peak = gap;
      for (int j = 1; j <= 9; j += 4)
        above += gap_is_clear(end - (gap + j) * MW * INKS);
      bare += gap;
      count++;
    }
    down += gap < tail;
    tail = gap;
  }
  /* A foreground streak may cross the exposed ground. Count the
   * painted samples above it as a group, across all three levels. */
  if (count < 14 || bare < 105 || peak - tail < 4 || down < 4 || down > peak - tail + 2 ||
      above * 4 > 5 * count || !backdrop(right))
    return 0;
  /* Smoke, contrails and single bolts also taper off diagonally.
   * A backdrop should hide most of the ground above the contour.
   * Measure the change between the two ground colours. Looking for
   * unpainted pixels alone would count an additive trail as opaque. */
  int solid = 0, samples = 0;
  for (int y = 1; y < MH - 48; y += 2)
    for (int x = 2; x < MW; x += 4) {
      const float *p = rgb + (y * MW + x) * INKS;
      float pass = 0;
      for (int c = 0; c < 3; c++)
        pass += fabsf(p[c + 3] - p[c]);
      solid += 2 * pass < 3 * GREY;
      samples++;
    }
  if (solid * 2 < samples)
    return 0;
  *b = (Break){.handle = -1, .track = -1, .side = 7, .right = right, .rows = MW, .steps = count * 4,
               .x = right ? EDGE : -EDGE, .y = MH - peak, .much = 2 * peak};
  return 1;
}

/* A strip can cover the very bottom and leave a translucent triangular
 * opening immediately above it. Look for a level base with opaque pixels
 * below and a sloping roof. Test how much of the second ground gets through,
 * since a foreground streak can partially shade the opening. */
static int transmission(const float *p, int high) {
  for (int c = 0; c < 3; c++) {
    float light = fabsf(p[3 + c] - p[c]);
    if (high ? light < 0.7f * GREY : light > 0.25f * GREY)
      return 0;
  }
  return 1;
}

static int covered_corner(int right, const float *rgb, Break *b) {
  const int step = MW * INKS;
  for (int y = MH - 3; y >= MH - 48; y--) {
    int first = 0, last = 0, count = 0, area = 0;
    for (int i = 0; i < 24; ++i) {
      int x = right ? MW - 3 - 4 * i : 2 + 4 * i;
      const float *p = rgb + (y * MW + x) * INKS;
      if (!transmission(p, 1) || !transmission(p + step, 0))
        break;
      int h = 1;
      while (h < 32 && transmission(p - h * step, 1))
        ++h;
      if (h == 32 || !transmission(p - (h + 1) * step, 0))
        break;
      if (!i)
        first = h;
      else if (abs(last - h) > 2 || h > last + 1)
        break;
      last = h;
      count++;
      area += h;
    }
    if (count >= 9 && area >= 38 && first >= 6 && first - last >= 4 && backdrop(right)) {
      *b = (Break){.handle = -1, .track = -1, .side = 7, .right = right, .rows = MW, .steps = count * 4,
                   .x = right ? EDGE : -EDGE, .y = y - first, .much = 2 * first};
      return 1;
    }
  }
  return 0;
}

/* The dialogue window is translucent. A portrait can stop abruptly
 * underneath it without leaving any edge in the rows above LOW.
 * Work on the existing pair of composites. Count a sharp, sustained
 * step that reaches the bottom, outside the original framing. */
static int lower_edge(int right, const Canvas *at, float border, Break *result) {
  int best = 0;
  for (int x = 4; x < MW - 4; ++x) {
    float world = at->left + x;
    if (right ? world < fmaxf(LINE43, border) - 2 : world > fminf(-LINE43, border) + 2)
      continue;
    int count = 0, missed = 0;
    float total = 0;
    for (int y = MH - 1; y >= (112 + LOW) / 2; --y) {
      const float *q = margin + (y * MW + x) * INKS;
      float step = fminf(apart(q - INKS, q, 0), apart(q - INKS, q, 3));
      if (step >= 44 && apart(q - 3 * INKS, q + 2 * INKS, 0) >= step * 0.7f) {
        ++count;
        total += step;
      } else if (++missed > 2) {
        break;
      }
    }
    if (count >= 9 && count > best) {
      best = count;
      *result = (Break){.handle = -1, .track = -1, .side = 8, .right = right,
                        .rows = 112 - LOW, .steps = 2 * count, .x = world,
                        .y = 112 - count, .much = total / count};
    }
  }
  return best != 0;
}

/* The breaks of one frame's margins at least `least` long, at most max. only:
 * the instances whose own pictures are looked at; for all of them (-1), what
 * stands out by itself and the 4:3 border too. */
static int check_edges(const Inst *inst, int n, u64 only, int least, Break *out, int max, int portrait) {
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
      if (found < max)
        found += short_corner(s, margin, &out[found]) || (portrait && covered_corner(s, margin, &out[found]));
      if (portrait && found < max)
        found += lower_edge(s, &at, border, &out[found]);
      add_up(margin);
      for (int k = 0; k < 2 && found < max; k++) {
        Break *b = &out[found];
        k ? fronts(s, b) : bars(s, b);
        b->handle = b->track = -1;
        b->oblique = 0;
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
      if (k >= 0) {
        corners_of(k, x, y);
        if (found < max && (x[0] > 0) == s && wraps_across(k, x))
          found += visible_wrap(inst, n, only, k, inst[draws[k].inst].handle, s, &out[found]);
      }
      for (int e = 0; e < (k < 0 ? 1 : 4) && found < max; e++) {
        int i = k < 0 ? 0 : ENDS[e][0], j = k < 0 ? 1 : ENDS[e][1];
        /* What only 16:9 shows may end short of the border. */
        int all = k < 0 || draws[k].img.b & WIDE_HIDDEN;
        int slant = k >= 0 && stencil_edge(k, x[j] - x[i], y[j] - y[i]);
        int minimum = slant && least > 12 ? 12 : least;
        float from = all ? at.left : lo, to = all ? at.left + MW : hi;
        Break *b = &out[found];
        if (s ? fmaxf(x[i], x[j]) < from : fminf(x[i], x[j]) > to)
          continue;
        along(margin, &at, x[i], y[i], x[j], y[j], from, to, 4, b);
        if (4 * (b->steps + b->ridges) < minimum / 2 && 4 * b->bare < minimum / 2)
          continue;
        along(margin, &at, x[i], y[i], x[j], y[j], from, to, 1, b);
        if (b->steps + b->ridges < minimum && b->bare < minimum)
          continue;
        b->oblique = b->steps + b->ridges < least && b->bare < least ? -1 : slant;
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
        b->oblique = 0;
        b->disc = k < 0 || own;
        b->right = s;
        b->on = 0;
        found++;
      }
    }
  }
  return found;
}

int check_frame(const Inst *inst, int n, u64 only, int least, Break *out, int max) {
  return check_edges(inst, n, only, least, out, max, 0);
}

int check_portrait(const Inst *inst, int n, u64 only, int least, Break *out, int max) {
  return check_edges(inst, n, only, least, out, max, 1);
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
  int links, beam;
} Slim;
static const float *spot(const float *rgb, const Canvas *at, float x, float y) {
  int cx = (int)(x - at->left), cy = (int)(y + 112) / 2;
  return cx < 0 || cx >= at->nx || cy < 0 || cy >= at->ny ? 0 : rgb + (cy * at->nx + cx) * INKS;
}
/* A segmented chain can be wide, although each overlapping link is short.
 * Look for the same drawing at the next two pitches inwards and none
 * outwards. Include the 16:9-only copies in that last test. Restrict the
 * search to a single instance: another fighter can use the same UVs. */
static int last_link(int k, float ex, float ey, float dx, float dy, float length, float width) {
  const Sprite *s = &draws[k].img;
  float first = 2, second = 0;
  for (int j = 0; j < check_count; j++) {
    const Sprite *p = &draws[j].img;
    float x[4], y[4], ox, oy, along, across;
    if (j == k || draws[k].inst != draws[j].inst || !shown(j) ||
        s->u != p->u || s->v != p->v || s->du != p->du || s->dv != p->dv ||
        s->m[3] != p->m[3] || s->m[2] != p->m[2])
      continue;
    drawn_corners(j, x, y);
    ox = (x[0] + x[3]) / 2 - ex;
    oy = (y[0] + y[3]) / 2 - ey;
    along = (ox * dx + oy * dy) / length - 0.5f;
    across = fabsf(ox * dy - oy * dx);
    if (across > 0.6f * width || fabsf(along) < 0.22f || fabsf(along) > 1.6f)
      continue;
    if (along < 0)
      return 0;
    first = fminf(first, along);
    if (along >= 0.72f)
      second = second ? fminf(second, along) : along;
  }
  return first < 0.72f && fabsf(second - 2 * first) < 0.22f;
}
/* Additive rays never hide the ground. A narrow white core can stop
 * before a transparent rim and a separate flare can cover the end.
 * Follow the core on both sides, in the composite, so that a ray
 * continued by one or more strips is not counted as cut. */
static float core(const float *rgb, const Canvas *at, float x, float y, float dx, float dy, float width) {
  float best = 0;
  for (int i = -5; i <= 5; ++i) {
    float offset = width * (i * 0.08f);
    const float *c = spot(rgb, at, x + dy * offset, y - dx * offset);
    if (c)
      best = fmaxf(best, (c[0] + c[1] + c[2]) / 3);
  }
  return best;
}
static float beam_tip(float x, float y, float dx, float dy, float width) {
  static float rgb[96 * MH * INKS];
  Canvas at = {x - 48, 96, 96, MH, PLANES};
  float in = 255, past = 0;
  compose(&at, rgb);
  for (int i = 18; i <= 32; i += 7) {
    in = fminf(in, core(rgb, &at, x + dx * i, y + dy * i, dx, dy, width));
    if (fabsf(x - dx * i) < EDGE && fabsf(y - dy * i) < 110)
      past = fmaxf(past, core(rgb, &at, x - dx * i, y - dy * i, dx, dy, width));
  }
  return in >= 160 ? in - past : 0;
}

/* A broad additive beam can have a rounded core ending well before the
 * edge of its transparent quad. Follow the centre line towards the border.
 * A fan of rays can use several tinted layers per ray: compose each margin
 * once, with all the extensions, and use it throughout this pose. */
static float broad_tip(float x, float y, float dx, float dy, float width, int ready[2]) {
  static float sides[2][MW * MH * INKS];
  int right = x > 0;
  float end = copysignf(fminf(fabsf(x) + 12, EDGE - 2), x);
  float tip = y + (end - x) * dy / dx;
  Canvas at = {right ? INNER : -INNER - MW, MW, MW, MH, PLANES};
  float in = 255, past = 0;
  if (fabsf(tip) > 101 || tip > LOW - 4)
    return 0;
  if (!ready[right]) {
    compose(&at, sides[right]);
    ready[right] = 1;
  }
  for (int i = 34; i <= 62; i += 14)
    in = fminf(in, core(sides[right], &at, end + dx * i, tip + dy * i, dx, dy, width / 2));
  for (int i = 0; i < 6; i += 2)
    past = fmaxf(past, core(sides[right], &at, end + dx * i, tip + dy * i, dx, dy, width / 2));
  return in >= 150 ? in - past : 0;
}

int slim_ends(const Inst *inst, int n, Slim *out, int max) {
  static float rgb[48 * MH * INKS];
  int found = 0, ready[2] = {0, 0};
  pose_frame(inst, n);
  for (int k = 0; k < check_count && found < max; k++) {
    float x[4], y[4];
    int piece = draws[k].img.b & WIDE_HIDDEN;
    if (!shown(k) || (piece && draws[k].img.m[0] != 0x48))
      continue;
    drawn_corners(k, x, y);
    float a = hypotf(x[1] - x[0], y[1] - y[0]), b = hypotf(x[2] - x[0], y[2] - y[0]);
    int lies = a > b;
    float width = fminf(a, b), length = fmaxf(a, b);
    int links = width > SLIM || length < LONG * fmaxf(width, 6);
    int ray = draws[k].img.m[0] == 0x48 && length >= 320 && width <= 48 && length >= 10 * width;
    int broad = draws[k].img.m[0] == 0x48 && length >= 340 && width > 20 && width < 136 && length > 3 * width;
    int slim = !piece && (ray || !links || (width >= 8 && width <= 32 && length >= 1.8f * width && length <= 128));
    if (!broad && !slim)
      continue;
    for (int e = 0; e < 2 && found < max; e++) {
      int i = lies ? e : 2 * e, j = i + (lies ? 2 : 1), p = lies ? 1 - e : 2 - 2 * e, q = p + (lies ? 2 : 1);
      float ex = (x[i] + x[j]) / 2, ey = (y[i] + y[j]) / 2, far = fmaxf(a, b);
      float dx = ((x[p] + x[q]) / 2 - ex) / far, dy = ((y[p] + y[q]) / 2 - ey) / far; /* inwards */
      if (broad && fabsf(dx) >= 0.84f && ex * dx < 0 && fabsf(ex) >= LINE43 && fabsf(ex) < EDGE + 60) {
        float contrast = broad_tip(ex, ey, dx, dy, width, ready);
        if (contrast >= 64) {
          out[found++] = (Slim){inst[draws[k].inst].handle, draws[k].track, ex, ey, contrast, 0, 2};
          continue;
        }
      }
      if (!slim || fabsf(ex) < LINE43 || fabsf(ex) > EDGE - 12 || ex * dx > 0 || fabsf(dx) < 0.3f || ey < -106 || ey > LOW - 8)
        continue;
      if (ray && fabsf(ex - 18 * dx) < EDGE && fabsf(ey - 18 * dy) < 110) {
        float contrast = beam_tip(ex, ey, dx, dy, width);
        if (contrast >= 100) {
          out[found++] = (Slim){inst[draws[k].inst].handle, draws[k].track, ex, ey, contrast, 0, 1};
          continue;
        }
      }
      if (links && (ray || !last_link(k, ex, ey, dx, dy, length, width)))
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
        out[found++] = (Slim){inst[draws[k].inst].handle, draws[k].track, ex, ey, much, links, 0};
    }
  }
  return found;
}

/* The whole of 16:9 above the message window, as means over cells of 8 by 8
 * units. view: how the frame is seen, zoom, shift and lift; given one, by that,
 * else that of its own note goes there. */
#define CW 107
#define CH 23
void sample_cells(const Inst *inst, int n, int given, float *view, u8 (*out)[3], int wing) {
  static float rgb[2 * CW * MH * 3];
  Canvas at = {-EDGE, 2 * EDGE, 2 * CW, MH, 1};
  /* Only comparisons to the stock drawing use given == 2. A shifted
   * camera must never create a second copy of an off-screen sprite. */
  const WideView *reference = given == 2 ? &check_view : 0;
  check_given = given ? view : 0;
  pose_frame(inst, n);
  check_given = 0;
  view[0] = check_view.zoom, view[1] = check_view.shift, view[2] = check_view.lift;
  shot_clear(2 * CW * MH);
  for (int i = 0; i < 2 * CW * MH * 3; i++)
    rgb[i] = GREY;
  for (int k = 0; k < check_count; k++) {
    if (!shown(k))
      continue;
    if (wing > 0 && 2 * wing < CW) {
      /* Between the centre samples the pulse test needs only the wings.
       * Clip the work, keeping the same canvas and subpixel positions. */
      shot_region(&scan_icons[k], &seen_poses[k], draws[k].bank, &at, GS_RANGE, rgb, 0, 2 * wing - 1, reference);
      shot_region(&scan_icons[k], &seen_poses[k], draws[k].bank, &at, GS_RANGE, rgb, 2 * (CW - wing), 2 * CW - 1, reference);
    } else
      shot_region(&scan_icons[k], &seen_poses[k], draws[k].bank, &at, GS_RANGE, rgb, 0, at.nx - 1, reference);
  }
  for (int y = 0; y < CH; y++)
    for (int x = 0; x < CW; x++)
      for (int c = 0; c < 3; c++) {
        float sum = 0;
        for (int i = 0; i < 8; i++)
          sum += rgb[((4 * y + i / 2) * 2 * CW + 2 * x + i % 2) * 3 + c];
        out[y * CW + x][c] = sum / 8;
      }
}

void frame_cells(const Inst *inst, int n, int given, float *view, u8 (*out)[3]) {
  sample_cells(inst, n, given, view, out, 0);
}

/* ---- What waits past the 4:3 border: scan_wide_waits.py. ---- */
#define PW 160 /* cells of 5.3 by 4 GS units */
#define PH 56
typedef struct {
  int inst, track, bank, inside, left, right, x0, x1, y0, y1, wide;
} Lone;

/* In a cut-in anchored to one side, 4:3 moved along with the actors.
 * The margin at the opposite side is now twice as wide. A shoulder
 * protruding a few cells past the old boundary is still entirely out
 * of the original picture. Keep ordinary camera tests centred. */
static int plain_column(int c) {
  if (check_view.zoom == 1 && fabsf(fabsf(check_view.shift) - (EDGE - LINE43)) < 0.1f)
    c -= check_view.shift > 0 ? 20 : -20;
  return c;
}

/* The coarse grid is enough for long runs. Small glints and thin parts
 * can fall between every sample, so also inspect cut boundaries at 640x448. */
#define FINE_W 640
#define FINE_H 448
_Static_assert(FINE_W * FINE_H <= SHOT_MAX, "endpoint canvas");
static float ground[FINE_W * FINE_H * 3], lone[FINE_W * FINE_H * 3], entire[PW * PH * 3];
static void paint_grid(int but, float *rgb, int width, int height) {
  Canvas at = {-EDGE, 2 * EDGE, width, height, 1};
  shot_clear(width * height);
  for (int i = 0; i < width * height * 3; i++)
    rgb[i] = GREY;
  for (int k = 0; k < check_count; k++)
    if (but < 0 ? k == -1 - but : k != but && shown(k))
      shot_paint(&scan_icons[k], &seen_poses[k], draws[k].bank, &at, GS_RANGE, rgb);
}
static void paint_all(int but, float *rgb) {
  paint_grid(but, rgb, PW, PH);
}
static int differs(const float *a, const float *b, int i, int least) {
  return fabsf(a[3 * i] - b[3 * i]) > least || fabsf(a[3 * i + 1] - b[3 * i + 1]) > least ||
         fabsf(a[3 * i + 2] - b[3 * i + 2]) > least;
}
/* Only one layer, over grey. No previous test may contribute. */
static void lone_clear(int width, int x0, int x1, int y0, int y1) {
  for (int y = y0; y < y1; y++)
    for (int i = width * y + x0; i < width * y + x1; i++) {
      shot_alpha[i] = 128;
      shot_depth[i] = -1e9f;
      lone[3 * i] = lone[3 * i + 1] = lone[3 * i + 2] = GREY;
    }
}

static int off_grey(const float *p, int contrast) {
  return fabsf(p[0] - GREY) > contrast || fabsf(p[1] - GREY) > contrast || fabsf(p[2] - GREY) > contrast;
}

/* Those that show past the border and nowhere inside it, each drawn alone;
 * wide: only 16:9 shows it. */
static int lone_grid(const Inst *inst, int n, int least, Lone *out, int max,
                     int width, int height, int contrast, int small) {
  int found = 0;
  const int wing = width / 8;
  const int shift = plain_column(0) * width / PW;
  pose_frame(inst, n);
  for (int k = 0; k < check_count && found < max; k++) {
    float x[4], y[4], far = 0;
    Lone q = {draws[k].inst, draws[k].track, draws[k].bank, 0, 0, 0, width, 0, height, 0, !!(draws[k].img.b & WIDE_HIDDEN)};
    if (!shown(k))
      continue;
    corners_of(k, x, y);
    for (int c = 0; c < 4; c++)
      far = fmaxf(far, fabsf(x[c]));
    if (far < LINE43 + (width == PW ? 8 : 0))
      continue;
    /* Rasterize on exactly the same grid. The area outside the
     * transformed bounds cannot contribute to the box. If the GS wraps
     * even one corner, the original full bounds must be used instead. */
    Canvas at = {-EDGE, 2 * EDGE, width, height, 1};
    int x0 = 0, x1 = width, y0 = 0, y1 = height * (LOW + 112) / 224;
    if (far < GS_RANGE / 2 && fabsf(y[0]) < GS_RANGE / 2 && fabsf(y[1]) < GS_RANGE / 2 &&
        fabsf(y[2]) < GS_RANGE / 2 && fabsf(y[3]) < GS_RANGE / 2) {
      float lx = fminf(fminf(x[0], x[1]), fminf(x[2], x[3]));
      float hx = fmaxf(fmaxf(x[0], x[1]), fmaxf(x[2], x[3]));
      float ly = fminf(fminf(y[0], y[1]), fminf(y[2], y[3]));
      float hy = fmaxf(fmaxf(y[0], y[1]), fmaxf(y[2], y[3]));
      /* Leave one spare cell on every side for rounding. */
      x0 = (int)fmaxf(x0, (lx + EDGE) * width / (2 * EDGE) - 1);
      x1 = (int)fminf(x1, (hx + EDGE) * width / (2 * EDGE) + 2);
      y0 = (int)fmaxf(y0, (ly + 112) * height / 224 - 1);
      y1 = (int)fminf(y1, (hy + 112) * height / 224 + 2);
    }
    if (x0 >= x1 || y0 >= y1)
      continue;
    /* The survey checks many intermediate poses. Restrict that pass
     * to thin parts at the edge. The endpoint check has no size limit. */
    if (small && (x1 - x0 > 43 || y1 - y0 > 72 ||
                  (x0 + shift >= wing && x1 + shift <= width - wing)))
      continue;
    /* The final test excludes the drawing as soon as one cell shows
     * inside 4:3. For large pieces try a column inside it first. */
    int lo = x0, hi = x1;
    if (lo < wing - shift)
      lo = wing - shift;
    if (hi > width - wing - shift)
      hi = width - wing - shift;
    if (hi - lo > 12) {
      int c = (lo + hi) / 2;
      lone_clear(width, c, c + 1, y0, y1);
      shot_columns(&scan_icons[k], &seen_poses[k], draws[k].bank, &at, GS_RANGE, lone, c, c);
      int r = y0;
      while (r < y1 && !off_grey(lone + 3 * (r * width + c), contrast))
        r++;
      if (r < y1)
        continue;
    }
    lone_clear(width, x0, x1, y0, y1);
    shot_columns(&scan_icons[k], &seen_poses[k], draws[k].bank, &at, GS_RANGE, lone, x0, x1 - 1);
    for (int r = y0; r < y1 && !q.inside; r++)
      for (int c = x0; c < x1; c++)
        if (off_grey(lone + 3 * (r * width + c), contrast)) {
          int column = c + shift;
          int side = column < wing ? 0 : column >= width - wing ? 1 : 2;
          *(side == 2 ? &q.inside : side ? &q.right : &q.left) += 1;
          q.x0 = c < q.x0 ? c : q.x0, q.x1 = c >= q.x1 ? c + 1 : q.x1;
          q.y0 = r < q.y0 ? r : q.y0, q.y1 = r >= q.y1 ? r + 1 : q.y1;
        }
    if (!q.inside && q.left + q.right >= least)
      out[found++] = q;
  }
  return found;
}
int lone_pictures(const Inst *inst, int n, int least, Lone *out, int max) {
  return lone_grid(inst, n, least, out, max, PW, PH, 24, 0);
}

int fine_pictures(const Inst *inst, int n, int least, Lone *out, int max) {
  return lone_grid(inst, n, least, out, max, FINE_W, FINE_H, 12, 0);
}

int small_pictures(const Inst *inst, int n, int least, Lone *out, int max) {
  return lone_grid(inst, n, least, out, max, FINE_W, FINE_H, 12, 1);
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
static int separate_pictures(const Inst *inst, int n, float (*out)[8], int max, int boxes_only) {
  int found = 0, painted = 0;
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
    if (boxes_only) {
      /* Defer the pixel count. The drawing index is valid only for
       * this exact pose, including the clocks of all children. */
      q[2] = -1;
      q[3] = k;
      continue;
    }
    /* Every destination-alpha layer compares to the same full pose.
     * The omitted-layer renders go to lone, leaving entire unchanged. */
    if (through && !painted) {
      paint_all(check_count, entire);
      painted = 1;
    }
    paint_all(through ? k : -1 - k, lone);
    for (int i = 0; i < PW * PH * (LOW + 112) / 224; i++)
      if (differs(lone, through ? entire : ground, i, 24)) {
        int column = plain_column(i % PW);
        q[column < 20 || column >= PW - 20 ? 3 : 2]++;
      }
  }
  return found;
}
int all_apart(const Inst *inst, int n, float (*out)[8], int max) {
  return separate_pictures(inst, n, out, max, 0);
}
int apart_boxes(const Inst *inst, int n, float (*out)[8], int max) {
  return separate_pictures(inst, n, out, max, 1);
}
/* A wait needs only the inside count for layers touching the candidate.
 * Keep the measured counts with the boxes, including zero. Do not use
 * geometric bounds as a substitute for coverage after GS wrap. */
int apart_inside(const Inst *inst, int n, float (*rows)[8], const unsigned char *wanted, int count, int holds) {
  int painted = 0;
  pose_frame(inst, n);
  for (int i = 0; i < PW * PH * 3; i++)
    ground[i] = GREY;
  for (int j = 0; j < count; j++) {
    float *q = rows[j];
    if (!wanted[j])
      continue;
    if (q[2] < 0) {
      int k = (int)q[3];
      if (k < 0 || k >= check_count || draws[k].inst != (int)q[0] || draws[k].track != (int)q[1])
        return -1;
      int through = (scan_icons[k].image.m[0] >> 4 & 3) == 1;
      if (through && !painted) {
        paint_all(check_count, entire);
        painted = 1;
      }
      paint_all(through ? k : -1 - k, lone);
      q[2] = 0;
      for (int i = 0; i < PW * PH * (LOW + 112) / 224; i++) {
        int column = plain_column(i % PW);
        if (column >= 20 && column < PW - 20 && differs(lone, through ? entire : ground, i, 24))
          q[2]++;
      }
    }
    if (q[2] >= holds)
      return 1;
  }
  return 0;
}
/* How many cells of the picture change without one that lone_pictures found. */
static int without_layer(const Inst *inst, int n, int which, int track, int cells, int contrast,
                         int width, int height) {
  int seen = 0;
  pose_frame(inst, n);
  for (int k = 0; k < check_count; k++)
    if (draws[k].inst == which && draws[k].track == track && shown(k)) {
      paint_grid(check_count, ground, width, height);
      paint_grid(k, lone, width, height);
      for (int i = 0; i < cells; i++)
        seen += differs(lone, ground, i, contrast);
    }
  return seen;
}

int lone_seen(const Inst *inst, int n, int which, int track) {
  return without_layer(inst, n, which, track, PW * PH * (LOW + 112) / 224, 16, PW, PH);
}

int fine_seen(const Inst *inst, int n, int which, int track) {
  return without_layer(inst, n, which, track, FINE_W * FINE_H * (LOW + 112) / 224, 8, FINE_W, FINE_H);
}

/* Speed lines can be faint and show through the lower dialogue panel. */
int streak_seen(const Inst *inst, int n, int which, int track) {
  return without_layer(inst, n, which, track, PW * PH, 12, PW, PH);
}
