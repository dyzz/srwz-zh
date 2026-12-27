/* Which pictures of a frame lie past the 4:3 border alone, for
 * docs/battle-wide-re1/scan_wide_parked.py. */
#include "wide_check.c"

#define PW 160 /* cells of 5.3 by 4 GS units */
#define PH 56
typedef struct {
  int inst, track, bank, inside, left, right, x0, x1, y0, y1;
} Lone;

static float ground[PW * PH * 3], lone[PW * PH * 3];
static void paint_all(int but, float *rgb) {
  Canvas at = {-EDGE, 2 * EDGE, PW, PH, 1};
  for (int i = 0; i < PW * PH; i++)
    shot_alpha[i] = 128;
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
/* Those that show past the border and nowhere inside it, each drawn alone. */
int lone_pictures(const Inst *inst, int n, int least, Lone *out, int max) {
  int found = 0;
  pose_frame(inst, n);
  for (int i = 0; i < PW * PH * 3; i++)
    ground[i] = GREY;
  for (int k = 0; k < check_count && found < max; k++) {
    float x[4], y[4], far = 0;
    Lone q = {draws[k].inst, draws[k].track, draws[k].bank, 0, 0, 0, PW, 0, PH, 0};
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
 * past it, drawn alone, and its box in GS units from the middle. */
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
    q[4] = fminf(fminf(x[0], x[1]), fminf(x[2], x[3])), q[5] = fmaxf(fmaxf(x[0], x[1]), fmaxf(x[2], x[3]));
    q[6] = fminf(fminf(y[0], y[1]), fminf(y[2], y[3])), q[7] = fmaxf(fmaxf(y[0], y[1]), fmaxf(y[2], y[3]));
    found++;
    paint_all(-1 - k, lone);
    for (int i = 0; i < PW * PH * (LOW + 112) / 224; i++)
      if (differs(lone, ground, i, 24))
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
