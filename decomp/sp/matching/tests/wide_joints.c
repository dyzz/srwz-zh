/* Catch single-pixel cracks between textured strips. The floating-point
 * polygons can tile perfectly while their vertices, truncated to 12.4
 * for the GS, no longer do. Work on one field (640 x 224). */
#include "wide_check.c"

typedef struct {
  float x, y, u, v;  /* increasing major coordinate x..u, minor y..v */
  int vertical, lower, draw;
} JointEdge;

/* emit_sprite converts XY to 12.4 first. hud_scale_x in
 * tools/widescreen/hud.S then adds (0x8002 - X) >> 2 to X. The order
 * matters: truncating an already squeezed float drops rightmost dots in
 * both fields and can exchange a gap and a double draw. The caller has
 * the continuous projected x; undo the 3/4 scale before truncating. */
int joint_fixed(float p, int horizontal) {
  if (!horizontal)
    return (int)floorf(p * 16);
  int x = (int)floorf((p - 320) * 64 / 3);
  return 320 * 16 + x + ((2 - x) >> 2);
}

typedef struct {
  int x, y, u, v;
} JointLine;

static JointLine joint_line(const JointEdge *e) {
  int s = e->vertical;
  return (JointLine){joint_fixed(e->x, !s), joint_fixed(e->y, s),
                     joint_fixed(e->u, !s), joint_fixed(e->v, s)};
}

/* First integer pixel on or beyond the line at major coordinate m.
 * GS pixel centres are integers. Include a top or left boundary, exclude
 * the opposite one. Use integer arithmetic even for very shallow edges. */
static int joint_limit(const JointLine *e, int m, int vertical) {
  int dx = e->u - e->x, dy = e->v - e->y;
  long long a = (long long)e->y * dx + (long long)(16 * m - e->x) * dy;
  /* Scanlines run in X. When iterating a shallow descending edge in X
   * instead, its intersection is a right (exclusive) bound on X. At
   * exact equality the lower region therefore starts one row later. */
  return (int)(a / (16 * dx)) + (a % (16 * dx) > 0 ||
          (!vertical && dy > 0 && a % (16 * dx) == 0));
}

/* The EE and the host can land on different sides of a truncation
 * boundary. Probe 1/64 of one GS unit on either side of the nominal
 * coordinate *before* the HUD squeeze. For an increasing slope a smaller
 * major coordinate moves the line up in the minor coordinate. Move in
 * the opposite direction for a decreasing slope. This is a sensitivity
 * test, never a claim that the GS uses a different fill rule. */
static JointLine joint_bound(const JointEdge *e, int direction) {
  int s = e->vertical;
  float step = direction / 1024.f;
  float major = (s ? step : .75f * step) * (e->v > e->y ? -1 : 1);
  float minor = s ? .75f * step : step;
  return (JointLine){joint_fixed(e->x + major, !s), joint_fixed(e->y + minor, s),
                     joint_fixed(e->u + major, !s), joint_fixed(e->v + minor, s)};
}

/* lo is a piece's lower bound on the minor coordinate, hi its neighbour's
 * upper bound. Only look where the unquantized edges coincide. */
int joint_samples(const JointEdge *lo, const JointEdge *hi, int out[][2], int cap, int roundoff) {
  int n = 0, vert = lo->vertical;
  if (vert != hi->vertical || lo->x >= hi->u || hi->x >= lo->u ||
      (lo->x == hi->x && lo->y == hi->y && lo->u == hi->u && lo->v == hi->v))
    return 0;
  float dx = lo->u - lo->x, dy = lo->v - lo->y;
  if (fabsf((hi->y - lo->y)*dx - (hi->x - lo->x)*dy) > dx / 128 ||
      fabsf((hi->v - lo->y)*dx - (hi->u - lo->x)*dy) > dx / 128)
    return 0;
  JointLine a = joint_line(lo), b = joint_line(hi);
  if (a.u <= a.x || b.u <= b.x)
    return 0;
  JointLine left = a, right = b;
  if (roundoff) {
    if (!dy || hi->y == hi->v)
      return 0;
    left = joint_bound(lo, 1);
    right = joint_bound(hi, -1);
    if (left.u <= left.x || right.u <= right.x ||
        (left.x == a.x && left.y == a.y && left.u == a.u && left.v == a.v &&
         right.x == b.x && right.y == b.y && right.u == b.u && right.v == b.v))
      return 0;
  }
  /* Apply the half-open pixel rule to the fixed endpoints. */
  int start = ((a.x > b.x ? a.x : b.x) + 15) / 16;
  int end = ((a.u < b.u ? a.u : b.u) + 15) / 16;
  if (start < 0)
    start = 0;
  if (end > (vert ? 224 : 640))
    end = vert ? 224 : 640;
  for (int m = start; m < end; m++) {
    int k = joint_limit(&right, m, vert);
    if (k >= 0 && k < (vert ? 640 : 224) && k < joint_limit(&left, m, vert)) {
      /* Separate the uncertain samples from the ordinary report. */
      if (roundoff && (16*m < left.x || 16*m < right.x || 16*m >= left.u || 16*m >= right.u ||
                       (k >= joint_limit(&b, m, vert) && k < joint_limit(&a, m, vert))))
        continue;
      if (n == cap)
        return -1;
      out[n][vert] = m;
      out[n++][!vert] = k;
    }
  }
  return n;
}

int joint_pixels(const JointEdge *lo, const JointEdge *hi, int out[][2], int cap) {
  return joint_samples(lo, hi, out, cap, 0);
}

/* From two ends and a point inside the quad. */
static int joint_edge(JointEdge *e, float a[2], float b[2], float inside[2], int draw) {
  int s = fabsf(a[1] - b[1]) > fabsf(a[0] - b[0]), t = !s;
  if (a[s] > b[s]) {
    float *swap = a;
    a = b;
    b = swap;
  }
  if (b[s] - a[s] < 1 || b[s] <= 0 || a[s] >= (s ? 224 : 640) ||
      fmaxf(a[t], b[t]) < 0 || fminf(a[t], b[t]) >= (s ? 640 : 224))
    return 0;
  float cross = (b[s] - a[s])*(inside[t] - a[t]) - (b[t] - a[t])*(inside[s] - a[s]);
  if (fabsf(cross) < 0.01f)
    return 0;
  *e = (JointEdge){a[s], a[t], b[s], b[t], s, cross > 0, draw};
  return 1;
}

/* Ask what the two pieces contribute at one field sample, over both black
 * and light grey. This is only a visibility estimate. Keep geometric hits
 * even when a clear texel or a later opaque layer hides them. */
static void joint_colour(int count, const WideView *view, const int *r, int passes, float colour[6]) {
  Canvas at = {-.51f, 1, 1, 1, 2};
  float x = (r[3] - 320) / .75f, y = r[4] - 112 + r[12] * .5f;
  shot_clear(1);
  for (int i = 0; i < 6; i++)
    colour[i] = i < 3 ? 0 : 192;
  for (int k = 0; k < count; k++) {
    Draw *d = &draws[k];
    int selected = d->inst == r[0] && (d->track == r[1] || d->track == r[2]);
    if (!d->img.u || !WIDE_SHOWS(&d->img) || (selected && !passes))
      continue;
    Transform moved, seen = *placed(&moved, &scan_poses[k], view);
    seen.world.m.f[3][0] -= WIDE_CENTRE;
    seen.world.m.f[3][1] -= WIDE_CENTRE;
    spread(&d->img, &seen);
    /* shot_region samples at 0.51 in a one-pixel canvas. */
    seen.world.m.f[3][0] -= x;
    seen.world.m.f[3][1] += (224 * .51f - 112) - y;
    shot_paint(&scan_icons[k], &seen, d->bank, &at, GS_RANGE, colour);
    if (selected && passes == 2)
      shot_paint(&scan_icons[k], &seen, d->bank, &at, GS_RANGE, colour);
  }
}

/* Return instance, two tracks, column, row, maximum change, the two
 * RGB values over black and the field phase. */
int frame_joints(const Inst *inst, int n, int out[][13], int cap, int overlaps, int roundoff) {
  static JointEdge edges[4 * (sizeof draws / sizeof draws[0])];
  int count = collect(inst, n, 1.f), used = 0, found = 0;
  WideView view = frame_view();
  for (int k = 0; k < count; k++) {
    const Sprite *p = &draws[k].img;
    if (!p->u || !p->v || (p->b & B_SOLID) || B_TRIANGLE(p->b) || !WIDE_SHOWS(p))
      continue;
    Transform moved, *pose = placed(&moved, &scan_poses[k], &view);
    float q[4][2];
    for (int c = 0; c < 4; c++) {
      Vector v = {.v = {p->cx + (c & 1 ? p->u : 0), p->cy + (c & 2 ? p->v : 0), 0, 1}};
      transform_point((Matrix *)&pose->world.m, &v);
      q[c][0] = (v.v[0] - WIDE_CENTRE) * .75f + 320;
      q[c][1] = v.v[1] - WIDE_CENTRE + 112;
    }
    int prior = used;
    for (int a = 0; a < 4; a++) {
      JointEdge *e = &edges[used];
      if (!joint_edge(e, q[a], q[a ^ (a == 0 || a == 3 ? 1 : 2)], q[3-a], k))
        continue;
      used++;
      for (int i = prior - 1; i >= 0; i--) {
        const JointEdge *b = &edges[i];
        const Draw *other = &draws[b->draw];
        if (e->lower == b->lower || draws[k].inst != other->inst ||
            !((p->b | other->img.b) & WIDE_HIDDEN))
          continue;
        if (e->vertical != b->vertical)
          continue;
        int from = e->lower != overlaps;
        JointEdge lo = from ? *e : *b, hi = from ? *b : *e;
        for (int phase = 0; phase < 2; phase++) {
          /* The second field samples a half line below the first. */
          if (phase && e->vertical) {
            lo.x -= .5f; lo.u -= .5f; hi.x -= .5f; hi.u -= .5f;
          } else if (phase) {
            lo.y -= .5f; lo.v -= .5f; hi.y -= .5f; hi.v -= .5f;
          }
          int points[640][2];
          int size = joint_samples(&lo, &hi, points, 640, roundoff);
          if (size < 0 || found + size > cap)
            return -1;
          for (int j = 0; j < size; j++) {
            int *r = out[found++];
            r[0] = draws[k].inst;
            r[1] = other->track;
            r[2] = draws[k].track;
            r[3] = points[j][0];
            r[4] = points[j][1];
            r[12] = phase;
          }
        }
      }
    }
  }
  if (found) {
    count = collect_view(inst, n, 1.f, 1);
    for (int j = 0; j < found; j++) {
      float full[6], actual[6], peak = 0;
      int *r = out[j];
      joint_colour(count, &view, r, 1, full);
      joint_colour(count, &view, r, overlaps ? 2 : 0, actual);
      for (int i = 0; i < 6; i++)
        peak = fmaxf(peak, fabsf(full[i] - actual[i]));
      r[5] = (int)roundf(peak);
      for (int i = 0; i < 3; i++) {
        r[6+i] = (int)roundf(full[i]);
        r[9+i] = (int)roundf(actual[i]);
      }
    }
  }
  return found;
}
