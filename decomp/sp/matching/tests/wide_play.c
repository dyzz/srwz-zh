/* Offline player of the battle animations: the frames of a script posed with
 * the matched key, transform and colour code (wide_geometry.c), in the bins the
 * renderer would draw them from, for the rules of wide/rules (wide_bake.c); and
 * painted, without a rasterizer's exactness, for pictures of whole frames.
 * Sprites only: no actors but those loaded as scripts, no background, HUD or
 * dialogue. */
#ifndef WIDE_PLAY /* wide_parked.c has it twice */
#define WIDE_PLAY
#include <stdlib.h>
#include "wide_geometry.c"
/* The baker and the checker use more of these than the player does alone. */
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wunused-function"
#include "../wide/rules/wide_rules.c"
#pragma clang diagnostic pop

#define KEY 60
#define HALF43 320.0f

/* A loaded sequence keeps its keys; an instance names a sequence, its own
 * clock and, unless it has a camera, the owner instance and track whose
 * transform is its root's parent (attach_other_part, bind_part), or -2 for a
 * cut-in, which stands on the view. */
#define MAXSEQ 512
#define MAXTRACK 1024
#define MAXINST 48
typedef struct {
  u8 *keys;
  int counts[MAXTRACK], offsets[MAXTRACK];
  int last[MAXTRACK]; /* the key sample_at came to: frames mostly go on from there */
  u16 parents[MAXTRACK];
  u8 kinds[MAXTRACK];
  int tracks, camera, bank;
} Loaded;
typedef struct {
  int handle, time, owner, owner_track;
} Inst;
static Loaded loaded[MAXSEQ];
static int nloaded;
static int posed; /* whether draws and poses are those of the last frame asked */
static Transform poses[MAXINST][MAXTRACK];

void clear_seqs(void) {
  for (int i = 0; i < nloaded; i++)
    free(loaded[i].keys);
  nloaded = posed = 0;
}

int load_seq(const u8 *keys, const int *counts, const u16 *parents,
             const u8 *kinds, int tracks, int camera) {
  Loaded *s;
  int total = 0;
  if (nloaded >= MAXSEQ || tracks > MAXTRACK || tracks < 1)
    return -1;
  s = &loaded[nloaded];
  for (int i = 0; i < tracks; i++) {
    s->offsets[i] = total;
    s->counts[i] = counts[i];
    s->parents[i] = parents[i];
    s->kinds[i] = kinds[i];
    s->last[i] = 0;
    total += counts[i];
  }
  s->keys = malloc(total * KEY);
  memcpy(s->keys, keys, total * KEY);
  s->tracks = tracks;
  s->camera = camera;
  s->bank = 0;
  return nloaded++;
}

static void sample_at(Loaded *s, int i, int t, Sprite *out) {
  const u8 *k = s->keys + s->offsets[i] * KEY;
  int n = s->counts[i], a = s->last[i], b;
  if (*(const u16 *)(k + a * KEY) > t)
    a = 0;
  while (a + 1 < n && *(const u16 *)(k + (a + 1) * KEY) <= t)
    a++;
  s->last[i] = a;
  b = (a + 1) % n;
  sample_key(k + a * KEY + 8, k + b * KEY + 8, *(const u16 *)(k + a * KEY),
             *(const u16 *)(k + b * KEY), t, out);
}

int seq_bank(int handle, int bank) {
  if (handle < 0 || handle >= nloaded)
    return -1;
  loaded[handle].bank = bank;
  posed = 0;
  return 0;
}

/* The map-space quadrilateral measure_view sees, per clock. Same facing_transform and corner projection as measure_view, but all four
 * corners are kept so rotated views are exact. Corners are (-half,-112),
 * (half,-112), (-half,112), (half,112), out[2k], out[2k+1] = x, y. */
int view_seq(int handle, int length, float face, float half, float *out) {
  Loaded *s = &loaded[handle];
  Sprite img;
  Transform t;
  if (!s->camera)
    return -1;
  for (int c = 0; c < length; c++) {
    sample_at(s, 0, c, &img);
    facing_transform(&t, &img, face);
    combine_matrix(&t, 0);
    for (int i = 0; i < 4; i++) {
      Vector v = {.v = {i & 1 ? half : -half, i & 2 ? 112 : -112, 0, 1}};
      project_vector(&v, &t.world.m, &v);
      out[c * 8 + 2 * i] = v.v[0];
      out[c * 8 + 2 * i + 1] = v.v[1];
    }
  }
  return length;
}

/* The camera sprite of a sequence at one clock, as measure_view reads it
 * from LayerInfo.keys.output.image (for offline renders). */
int seq_camera(int handle, int clock, Sprite *out) {
  Loaded *s = &loaded[handle];
  if (!s->camera)
    return -1;
  sample_at(s, 0, clock, out);
  return 0;
}

static Renderer wide_renderer;

/* The pictures as they were read last, a palette entry (or half of one) for each
 * texel in its row: where a texel is stored takes longer to work out than to
 * read. firm_places, raw_ends and seam_ends keep pointers to several decoded
 * pictures at once. Give each bound picture its own slot until the next bind.
 * Evicting by address hash made earlier pictures depend on allocation order. */
static u8 *plains[19 * 2 * 8];
static void forget_plains(void) {
  for (size_t i = 0; i < sizeof plains / sizeof *plains; i++)
    free(plains[i]);
  memset(plains, 0, sizeof plains);
}
static const u8 *plain_of(int i, const Picture *info, const u8 *pixels) {
  int w = info->width, h = info->height, nibble;
  if (plains[i])
    return plains[i];
  plains[i] = malloc((size_t)w * h);
  for (int y = 0; y < h; y++)
    for (int x = 0; x < w; x++)
      if (info->format == 5)
        plains[i][y * w + x] = csm1(pixels[psmt8_offset(x, y, w)]);
      else {
        int at = psmt4_offset(x, y, w, &nibble);
        plains[i][y * w + x] = pixels[at] >> 4 * nibble & 15;
      }
  return plains[i];
}

/* Bind one TIM2 pack as bind_texture does: picture i's header at
 * data + headers[i], its pixels after the header, palettes every 1024 bytes
 * of picture 0's CLUT (clut, clut_size bytes). */
int bind_pack(int bank, int group, const u8 *data, const int *headers,
              int count, int clut, int clut_size) {
  Texture *t;
  if (bank < 0 || bank >= 19 || group < 0 || group > 1 || count > 8)
    return -1;
  t = &wide_renderer.textures[bank].slot[group];
  memset(t, 0, sizeof *t);
  forget_edges();
  forget_plains();
  for (int i = 0; i < count; i++) {
    const u8 *h = data + headers[i];
    t->pictures[i].info = (Picture *)h;
    t->pictures[i].pixels = (void *)(h + *(const u16 *)(h + 12));
  }
  /* bind_texture: one palette per started 256 colours, 1024 bytes apart.
   * A last, partial one reads on past the CLUT as the EE does. */
  for (int k = 0; k < 8 && 1024 * k < clut_size; k++)
    t->palettes[k] = (u8 *)data + clut + 1024 * k;
  return 0;
}

void unbind_packs(void) {
  memset(wide_renderer.textures, 0, sizeof wide_renderer.textures);
  forget_edges();
  forget_plains();
}

/* ---- One frame. ---- */
typedef struct {
  Sprite img;
  Transform pose;
  int bank, bin, order, track, inst;
} Draw;
static Draw draws[4096], found_draws[4096]; /* in drawing order; as they are found */
static int by_int(const void *x, const void *y) {
  return *(const int *)x - *(const int *)y;
}

/* The renderer's bins over draws, posed on the GS plane. */
static Bin scan_bins[1024];
static Tag scan_tags[4096];
static DrawPacket scan_packets[4096];
static Transform scan_poses[4096];
static Icon scan_icons[4096];
static void link_bins(int count) {
  for (int i = 0; i < 1024; i++) {
    scan_bins[i].head.next = &scan_bins[i].tail;
    scan_bins[i].tail.prev = &scan_bins[i].head;
  }
  for (int k = 0; k < count; k++) {
    Draw *d = &draws[k];
    Tag *tag = &scan_tags[k], *end = &scan_bins[d->bin].tail;
    scan_poses[k] = d->pose;
    scan_poses[k].world.m.f[3][0] += WIDE_CENTRE;
    scan_poses[k].world.m.f[3][1] += WIDE_CENTRE;
    scan_packets[k].t = &scan_poses[k];
    memset(&scan_icons[k], 0, sizeof scan_icons[k]);
    scan_icons[k].image = d->img;
    scan_icons[k].bank = d->bank;
    scan_packets[k].p = &scan_icons[k].image;
    tag->packet = &scan_packets[k];
    tag->prev = end->prev;
    tag->next = end;
    end->prev->next = tag;
    end->prev = tag;
  }
}

/* Every type-0 sprite of one frame, posed, in drawing order. Returns how
 * many. The game ticks a nested part from its node, so its draws come before
 * those of the owner's next node. */
static Transform scene_pose, oriented_pose, cutin_pose;
static int collected;
static void collect_part(const Inst *inst, int n, int j, float face, int wide) {
  Loaded *s = &loaded[inst[j].handle];
  int base = s->camera ? 1 : 0;
  Transform camera;
  Sprite img;
  if (s->camera) {
    sample_at(s, 0, inst[j].time, &img);
    inverse_scale_transform(&camera, &img, face);
    append_transform(&camera, &scene_pose);
  }
  for (int i = base; i < s->tracks; i++) {
    Transform *parent, *pose = &poses[j][i];
    sample_at(s, i, inst[j].time, &img);
    /* push_mounted of wide_units.c, which adds it to the finished matrix;
     * the place is the same. No script of the disc has the mark. */
    if (wide && i > base && (s->kinds[i] == 128 || s->kinds[i] == 129) &&
        (img.b & WIDE_OTHER)) {
      img.x += img.cx;
      img.y += img.cy;
    }
    sprite_transform(pose, &img);
    if (i == base)
      parent = s->camera ? &camera : inst[j].owner == -2 ? &cutin_pose
             : &poses[inst[j].owner][inst[j].owner_track];
    else if (((IconBits *)&img.b)[2].bit6)
      parent = &oriented_pose;
    else
      parent = &poses[j][s->parents[i] + base];
    combine_matrix(pose, parent);
    /* tick_child draws every type it has no case for. */
    if (i > base && s->kinds[i] != 1 &&
        (s->kinds[i] < 128 || s->kinds[i] > 133) && img.a == 0 &&
        (!(img.b & WIDE_HIDDEN) || (img.b & WIDE_OTHER))) {
      Draw *d = &found_draws[collected];
      int bin = (int)(512.0f + pose->world.m.f[3][2]);
      if (collected == 4096)
        abort();
      if (img.b & 0x20000000u)
        bin += img.z;
      d->img = img;
      d->pose = *pose;
      d->bank = s->bank;
      d->bin = bin < 0 || bin >= 1024 ? 1023 : bin;
      d->track = i;
      d->inst = j;
      d->order = collected++;
    }
    for (int q = j + 1; q < n; q++)
      if (inst[q].owner == j && inst[q].owner_track == i)
        collect_part(inst, n, q, face, wide);
  }
}

static int collect_view(const Inst *inst, int n, float face, int wide) {
  static Inst last[MAXINST];
  static float last_face;
  static int last_n, last_wide, order[4096];
  if (n > MAXINST)
    abort();
  /* A mounted unit's extra cx/cy apply only while wide_enabled is set.
   * Even at the same clock its children need two different matrices. */
  if (posed && wide == last_wide && n == last_n && face == last_face && !memcmp(inst, last, n * sizeof *inst))
    return collected;
  memcpy(last, inst, n * sizeof *inst);
  last_n = n;
  last_wide = wide;
  last_face = face;
  posed = 1;
  reset_transform(&scene_pose);
  scene_pose.local.scale.v[0] = 2;
  combine_matrix(&scene_pose, 0);
  oriented_pose = scene_pose;
  oriented_pose.world.m.f[0][0] *= face;
  /* attach_cutin parents the cut-in part to info->transform: the view,
   * mirrored by side, at scene_windows[0].depth (490). Owner -2 marks it. */
  cutin_pose = oriented_pose;
  cutin_pose.world.m.f[3][2] = 490;
  cutin_pose.local.translation.v[2] = 490;
  collected = 0;
  for (int j = 0; j < n; j++)
    if (inst[j].owner < 0)
      collect_part(inst, n, j, face, wide);
  for (int k = 0; k < collected; k++)
    order[k] = found_draws[k].bin << 12 | k;
  qsort(order, collected, sizeof *order, by_int);
  for (int k = 0; k < collected; k++)
    draws[k] = found_draws[order[k] & 4095];
  link_bins(collected);
  return collected;
}

static int collect(const Inst *inst, int n, float face) {
  return collect_view(inst, n, face, 1);
}

/* The matrix of a node of a frame as {xx, xy, yx, yy, x, y}, in GS units from
 * the middle of the screen. */
void node_matrix(const Inst *inst, int n, float face, int instance, int track, float *out) {
  const Transform *t = &poses[instance][track];
  collect(inst, n, face);
  for (int k = 0; k < 6; k++)
    out[k] = t->world.m.f[k < 4 ? k / 2 : 3][k % 2];
}

/* The view a frame is seen by. step_view sets it, or the caller. */
static const WideShot plain = {.at = {.zoom = 1}, .half = WIDE_HALF169};
WideShot play_view = {.at = {.zoom = 1}, .half = WIDE_HALF169};
int shot_view_size(void) { return sizeof(WideShot); }
int play_cutin = 0; /* the frames are those of an enlarged cut-in */

/* play_view for the next frame of a sequence, two fields on, eased as
 * shot_zoom and aim_view do. first: it starts one. */
void step_view(const Inst *inst, int n, float face, int first) {
  static Aim last;
  Aim now;
  float zoom = 1;
  play_view = plain;
  if (first) {
    memset(&last, 0, sizeof last);
    shot_zoom(-1, 1);
  }
  if (!collect(inst, n, face))
    return;
  wide_figure(&wide_renderer, scan_bins, &now);
  if (play_cutin)
    now.figure = 1;
  for (int field = 0; field < 2; field++) {
    aim_view(&last, &now, &play_view);
    zoom = play_cutin ? WIDE_ZOOM : shot_zoom(now.figure, last.zoom);
  }
  aim_zoom(&last, zoom, &play_view);
}

/* The sprite of a track at each of its first n clocks. Returns its bank. */
int play_samples(int handle, int track, int n, Sprite *out) {
  for (int t = 0; t < n; t++)
    sample_at(&loaded[handle], track, t, &out[t]);
  return loaded[handle].bank;
}

/* ---- Pictures of whole frames. ---- */

/* Where a textured draw takes its texels: emit_sprite's UV endpoints and
 * CLAMP_1. */
typedef struct {
  const Picture *info;
  const u8 *pixels, *clut;
  int order;
  float from[2], span[2];
  const u8 *plain; /* see plain_of */
  int low[2], high[2], mask[2], fix[2]; /* mask: -1 where it does not repeat */
} Texels;
static int shot_source(const Icon *q, int bank, Texels *o) {
  const Sprite *p = &q->image;
  u32 b = p->b;
  int group = p->m[3] & 3, picture = (p->m[3] >> 2) & 15;
  if (bank < 0 || bank >= 19 || group >= 2 || picture >= 8)
    return 0;
  Texture *tex = &wide_renderer.textures[bank].slot[group];
  TextureEntry *e = &tex->pictures[picture];
  int first[2] = {p->du & 511, p->dv & 511}, last[2];
  o->info = e->info;
  o->pixels = e->pixels;
  o->clut = tex->palettes[p->m[2] & 7];
  o->order = p->m[2] >> 3 & 31;
  if (!o->info || !o->clut || !o->pixels || (o->info->format != 4 && o->info->format != 5))
    return 0;
  o->plain = plain_of((bank * 2 + group) * 8 + picture, o->info, o->pixels);
  last[0] = b & B_EXPLICIT ? q->right : first[0] + p->u;
  last[1] = b & B_EXPLICIT ? q->bottom : first[1] + p->v;
  for (int k = 0; k < 2; k++) {
    int back = !(b & B_EXPLICIT) && (b & B_FLIP(k));
    o->from[k] = back ? last[k] : first[k];
    o->span[k] = back ? (float)first[k] - last[k] : (float)last[k] - first[k];
    o->mask[k] = -1;
    o->fix[k] = 0;
    o->low[k] = first[k];
    o->high[k] = last[k] - 1;
    if (B_MODE(b) == 1 && (b & B_REPEAT(k))) {
      o->mask[k] = p->m[4 + 2 * k] - 1;
      o->fix[k] = p->m[5 + 2 * k];
      o->low[k] = -(1 << 30);
      o->high[k] = 1 << 30;
    } else if (B_MODE(b) == 1) {
      o->low[k] += p->m[4 + 2 * k];
      o->high[k] = last[k] - p->m[5 + 2 * k];
    }
  }
  return 1;
}

/* The palette texel at (s, t), 0..1 across the quad; none outside the picture. */
static const u8 *shot_texel(const Texels *o, float s, float t) {
  float where[2] = {s, t};
  int at[2];
  for (int k = 0; k < 2; k++) {
    int v = (int)floorf(o->from[k] + where[k] * o->span[k]);
    v = v < o->low[k] ? o->low[k] : v > o->high[k] ? o->high[k] : v;
    at[k] = o->mask[k] == -1 ? v : (v & o->mask[k]) | o->fix[k];
  }
  if (at[0] < 0 || at[1] < 0 || at[0] >= o->info->width || at[1] >= o->info->height)
    return 0;
  int index = o->plain[at[1] * o->info->width + at[0]];
  return o->clut + 4 * (o->info->format == 5 ? index : csm1((o->order * 16 + index) & 255));
}

/* The columns x0..x1 where from + step * column can lie in 0..1, a pixel over. */
static void shot_span(float from, float step, int *x0, int *x1) {
  float a, b;
  if (fabsf(step) < 1e-7f) {
    if (from < -0.01f || from > 1.01f)
      *x1 = *x0 - 1;
    return;
  }
  a = -from / step;
  b = (1 - from) / step;
  *x0 = (int)fmaxf(*x0, floorf(fminf(a, b)) - 1);
  *x1 = (int)fminf(*x1, ceilf(fmaxf(a, b)) + 1);
}

/* Blend one sprite into an nx by ny RGB picture of x -half..half, with the
 * registers emit_sprite sends. TEST_1 drops a pixel of alpha 0,
 * unless told not to; any other also writes its alpha, which later draws may use
 * as a stencil (ALPHA_1 C = Ad), and its depth. The bins run back to front, but a sprite's w counts for the depth alone: with it even a clear
 * picture keeps out what is drawn after it. shot_clear first. */
#define SHOT_MAX (1024 * 448)
/* A corner further out than half of this comes in again from the other side. */
#define GS_RANGE 4096
static float shot_alpha[SHOT_MAX], shot_depth[SHOT_MAX];
static void shot_clear(int n) {
  for (int i = 0; i < n; i++)
    shot_alpha[i] = 128, shot_depth[i] = -1e9f;
}

/* Where a point lies in triangle c, c + 1, c + 2 of a strip whose corners the
 * GS has wrapped: its s and t in the picture. */
static int shot_strip(const float *x, const float *y, int c, float px, float py,
                      float *s, float *t) {
  float ex = x[c + 1] - x[c], ey = y[c + 1] - y[c];
  float fx = x[c + 2] - x[c], fy = y[c + 2] - y[c];
  float det = ex * fy - ey * fx, dx = px - x[c], dy = py - y[c];
  float i = (dx * fy - dy * fx) / det, j = (ex * dy - ey * dx) / det;
  if (fabsf(det) < 1e-6f || i < 0 || j < 0 || i + j >= 1)
    return 0;
  *s = c ? 1 - i : i; /* 1, 2, 3 are its corners 1:0, 0:1 and 1:1 */
  *t = c ? i + j : j;
  return 1;
}

/* The part of the scene a picture shows: columns from x = left on, `wide` units
 * in all; the rows are always -112..112. planes: how many pictures lie in rgb,
 * each over another colour. */
typedef struct {
  float left, wide;
  int nx, ny, planes;
} Canvas;
static void shot_region(const Icon *q, const Transform *pose, int bank,
                        const Canvas *at, float range, float *rgb, int first, int last, const WideView *reference) {
  int nx = at->nx, ny = at->ny, deep = 3 * at->planes;
  float wide = at->wide, left = at->left;
  /* A reference frame was drawn before the zoom. Its wrap interval moves
   * with the picture, while the actual 16:9 pass still uses the GS range. */
  float dx = reference ? reference->shift : 0, dy = reference ? reference->lift : 0;
  if (reference)
    range *= reference->zoom;
  const Sprite *p = &q->image;
  u32 b = p->b;
  int A = p->m[0] & 3, B = (p->m[0] >> 2) & 3, C = (p->m[0] >> 4) & 3,
      D = (p->m[0] >> 6) & 3, tri = B_TRIANGLE(b), solid = (b & B_SOLID) != 0;
  float vx[4], vy[4], one[4], two[4], begin[4], ramp[4], ex, ey, fx, fy, det;
  float lx = 1e9f, hx = -1e9f, ly = 1e9f, hy = -1e9f;
  int wraps = 0;
  Texels source;
  if (!solid && !shot_source(q, bank, &source))
    return;
  for (int c = 0; c < 4; c++) {
    Vector v = {.v = {p->cx + (c & 1 ? p->u : 0), p->cy + (c & 2 ? p->v : 0), 0, 1}};
    transform_point((Matrix *)&pose->world.m, &v);
    vx[c] = v.v[0];
    vy[c] = v.v[1];
    if (fabsf(vx[c] - dx) >= range / 2 || fabsf(vy[c] - dy) >= range / 2) {
      vx[c] -= range * floorf((vx[c] - dx) / range + 0.5f);
      vy[c] -= range * floorf((vy[c] - dy) / range + 0.5f);
      wraps = !tri;
    }
    lx = fminf(lx, vx[c]); hx = fmaxf(hx, vx[c]);
    ly = fminf(ly, vy[c]); hy = fmaxf(hy, vy[c]);
    one[c] = pose->world.rgba.v[c] *
             ((b & B_TINT) && !(B_MODE(b) == 2 && !solid) ? p->color[c] : 128);
    two[c] = pose->world.rgba.v[c] * p->m[4 + c];
  }
  for (int c = 0; c < 4; c++) {
    int fades = B_MODE(b) == 2;
    begin[c] = fades && !(b & B_REVERSE) ? two[c] : one[c];
    ramp[c] = !fades ? 0 : b & B_REVERSE ? two[c] - one[c] : one[c] - two[c];
  }
  ex = vx[1] - vx[0]; ey = vy[1] - vy[0];
  fx = vx[2] - vx[0]; fy = vy[2] - vy[0];
  det = ex * fy - ey * fx;
  if (fabsf(det) < 1e-6f && !wraps)
    return;
  int x0 = (int)fmaxf(0, ceilf((lx - left) * nx / wide - 0.51f));
  int x1 = (int)fminf(nx - 1, floorf((hx - left) * nx / wide - 0.51f));
  /* Keep the exact sampling grid when probing a few columns of a margin. */
  if (x0 < first)
    x0 = first;
  if (x1 > last)
    x1 = last;
  if (x1 < x0)
    return;
  int y0 = (int)fmaxf(0, ceilf((ly + 112) * ny / 224.0f - 0.51f));
  int y1 = (int)fminf(ny - 1, floorf((hy + 112) * ny / 224.0f - 0.51f));
  int along = (b & B_ALONGX) != 0, plain = !solid && B_TFX(b) == 1, high = (b & 0x8000u) != 0; /* FBA_1 */
  float depth = b & 0x20000u ? 1e9f /* over all */ : pose->world.m.f[3][2] + p->w + (b & 0x20000000u ? p->z : 0);
  float leaves = pose->world.m.f[3][2] + p->w + (b & 0x20000000u ? p->z : 0);
  float mine_of = (A == 0) - (B == 0), there_of = (A == 1) - (B == 1), over = D == 0, under = D == 1;
  for (int cy = y0; cy <= y1; cy++) {
    int from = x0, to = x1;
    float dy = -112 + (cy + 0.51f) * 224.0f / ny - vy[0], ty = dy * fx, sy = ex * dy;
    float *alpha = shot_alpha + cy * nx, *behind = shot_depth + cy * nx, *row = rgb + deep * cy * nx;
    if (!wraps) {
      float dx = left + 0.51f * wide / nx - vx[0];
      shot_span((dx * fy - ty) / det, wide / nx * fy / det, &from, &to);
      shot_span((sy - ey * dx) / det, wide / nx * -ey / det, &from, &to);
    }
    for (int cx = from; cx <= to; cx++) {
      /* A little off the pixel's centre: an edge at a whole unit would run
       * through it, and rounding leave the pixel to neither neighbour. */
      float dx = left + (cx + 0.51f) * wide / nx - vx[0];
      float s = (dx * fy - ty) / det, t = (sy - ey * dx) / det;
      float src[4], coef, by, *px = row + deep * cx;
      if (depth < behind[cx] ||
          (wraps ? !shot_strip(vx, vy, 0, dx + vx[0], dy + vy[0], &s, &t) &&
                       !shot_strip(vx, vy, 1, dx + vx[0], dy + vy[0], &s, &t)
                 : s < 0 || s >= 1 || t < 0 || t >= 1 || (tri == 1 && s + t > 1) || (tri == 2 && s + t < 1)))
        continue;
      by = along ? s : t;
      if (solid)
        for (int c = 0; c < 4; c++)
          src[c] = begin[c] + ramp[c] * by;
      else {
        const u8 *c = shot_texel(&source, s, t);
        if (!c)
          continue;
        for (int k = 0; k < 4; k++)
          src[k] = c[k];
        if (!plain)
          for (int k = 0; k < 4; k++)
            src[k] = src[k] * (begin[k] + ramp[k] * by) / 128.0f;
      }
      for (int c = 0; c < 4; c++)
        src[c] = src[c] > 255 ? 255 : src[c];
      if (src[3] < 1 && !(b & 0x10000u))
        continue;
      coef = C == 0 ? src[3] : C == 2 ? p->m[1] : alpha[cx];
      coef /= 128.0f;
      if (coef != 0 || D != 1) {
        float mine = coef * mine_of + over, there = coef * there_of + under;
        for (; px < row + deep * (cx + 1); px += 3)
          for (int c = 0; c < 3; c++) {
            float v = src[c] * mine + px[c] * there;
            px[c] = v < 0 ? 0 : v > 255 ? 255 : v;
          }
      }
      alpha[cx] = high && src[3] < 128 ? src[3] + 128 : src[3];
      behind[cx] = leaves;
    }
  }
}

static void shot_columns(const Icon *q, const Transform *pose, int bank,
                         const Canvas *at, float range, float *rgb, int first, int last) {
  shot_region(q, pose, bank, at, range, rgb, first, last, 0);
}

static void shot_paint(const Icon *q, const Transform *pose, int bank,
                       const Canvas *at, float range, float *rgb) {
  shot_columns(q, pose, bank, at, range, rgb, 0, at->nx - 1);
}

/* hud.S gives a battle the field's width by squeezing every draw to 3/4 about
 * the middle. It knows some plain fills by nothing but their depth and leaves
 * them as they are: on the screen they are 4/3 as wide as the pictures beside
 * them. The depths a program leaves, as GS Z >> 4; fills_kept of script_assets.py
 * reads them from the disc. None is right since the scripts themselves reach 16:9. */
int play_keeps[4];
static int spread_by(const Sprite *p, const Transform *pose) {
  u32 z = (u32)(32768.0f + pose->world.m.f[3][2] + p->w + (p->b & 0x20000000u ? p->z : 0));
  if (p->a || !(p->b & B_SOLID))
    return 0;
  for (int i = 0; i < 4; i++)
    if (play_keeps[i] && z == (u32)play_keeps[i])
      return 1;
  return 0;
}
/* t is seen from the middle of the screen. */
static void spread(const Sprite *p, Transform *t) {
  if (spread_by(p, t))
    for (int i = 0; i < 4; i++)
      t->world.m.f[i][0] *= 4.0f / 3;
}

/* Not 0: shot_frame paints only the instances with their bit set. */
unsigned long long shot_only = 0;

/* How 16:9 sees the frame collected: by its own note, else by play_view. */
static WideView frame_view(void) {
  WideView view;
  view_note(scan_bins, &view);
  return view.zoom == 1 && view.shift == 0 && view.lift == 0 ? play_view.at : view;
}

/* One frame over the colour bg, x -half..half, rows -112..112, into
 * rgb[3 * nx * ny]. wide: as 16:9 shows it. */
static int paint_frame(const Inst *inst, int n, float face, int wide, float half,
                       int nx, int ny, const float *bg, float *rgb, float range,
                       int omit_inst, int omit_track) {
  WideView view;
  Canvas canvas = {-half, 2 * half, nx, ny, 1};
  int count;
  if (nx * ny > SHOT_MAX)
    return -1;
  count = collect_view(inst, n, face, wide);
  view = frame_view();
  shot_clear(nx * ny);
  for (int i = 0; i < 3 * nx * ny; i++)
    rgb[i] = bg[i % 3];
  for (int k = 0; k < count; k++) {
    Draw *d = &draws[k];
    const Icon *icon = &scan_icons[k];
    Transform seen = d->pose, moved;
    if ((d->inst == omit_inst && d->track == omit_track) ||
        (shot_only && !(shot_only >> d->inst & 1)) || !d->img.u ||
        (wide ? !WIDE_SHOWS(&d->img) : (d->img.b & WIDE_HIDDEN) != 0))
      continue;
    if (wide) {
      seen = *placed(&moved, &scan_poses[k], &view);
      seen.world.m.f[3][0] -= WIDE_CENTRE;
      seen.world.m.f[3][1] -= WIDE_CENTRE;
      spread(&d->img, &seen);
    }
    shot_paint(icon, &seen, d->bank, &canvas, range, rgb);
  }
  return count;
}

int shot_frame(const Inst *inst, int n, float face, int wide, float half,
               int nx, int ny, const float *bg, float *rgb) {
  return paint_frame(inst, n, face, wide, half, nx, ny, bg, rgb,
                     GS_RANGE * half / (2 * WIDE_HALF169), -1, -1); /* smaller scenes: more */
}

/* Project a moving unit on its continuous path. A remote corner that
 * wraps through the GS range is not an entry from the opposite side.
 * The subsequent visibility test still uses the actual shot_frame. */
int unit_footprint(const Inst *inst, int n, float face, int wide, float half,
                   int nx, int ny, const float *bg, float *rgb) {
  return paint_frame(inst, n, face, wide, half, nx, ny, bg, rgb, INFINITY, -1, -1);
}

/* Where the corners of what 16:9 draws of a frame lie from the middle of the
 * screen: x, y of each, then the instance, the track, and 1 if it is one of
 * the disc's own. At most max of them. */
int shot_corners(const Inst *inst, int n, float face, float *out, int max) {
  int count = collect(inst, n, face), k, c, found = 0;
  WideView view = frame_view();
  for (k = 0; k < count && found < max; k++) {
    const Sprite *p = &draws[k].img;
    Transform moved, *t = placed(&moved, &scan_poses[k], &view);
    if (!p->u || !WIDE_SHOWS(p))
      continue;
    for (c = 0; c < 4; c++) {
      Vector v = {.v = {p->cx + (c & 1 ? p->u : 0), p->cy + (c & 2 ? p->v : 0), 0, 1}};
      transform_point((Matrix *)&t->world.m, &v);
      out[2 * c] = v.v[0] - WIDE_CENTRE;
      out[2 * c + 1] = v.v[1] - WIDE_CENTRE;
    }
    out[8] = draws[k].inst;
    out[9] = draws[k].track;
    out[10] = !(p->b & WIDE_HIDDEN);
    out += 11;
    found++;
  }
  return found;
}
#endif
