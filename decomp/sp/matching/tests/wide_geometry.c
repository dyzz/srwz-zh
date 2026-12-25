/* Static, ordinary single-camera geometry only. Use actual key interpolation,
 * child composition, point transforms and culling bounds. No game loop, packet
 * generator or rasterizer. Never dereference EE pointers on the host. */
#include "ak.h"
#include "ee_math.h"
#include <math.h>
#include <string.h>

#include "basis.c"
#include "blend_key.c"
#include "apply_color.c"
#include "sprite_pose.c"
#include "combine_matrix.c"
#include "transform_point.c"
#include "append_pose.c"

/* An input instead of a link-time address, for the 4:3 and 16:9 experiments.
 * A zero-initialized LayerInfo always takes case 0. */
static Vector corners[4];
#define single_corners corners
#include "view_bounds.c"
#undef single_corners
/* As on the disc (SP 0x487910 and 0x487950). */
const Vector paired_corners[4] = {{.v = {-200, -100, 0, 1}},
                                  {.v = {200, -100, 0, 1}},
                                  {.v = {-200, 80, 0, 1}},
                                  {.v = {200, 80, 0, 1}}},
             split_corners[4] = {{.v = {-200, -85, 0, 1}},
                                 {.v = {200, -85, 0, 1}},
                                 {.v = {-200, 65, 0, 1}},
                                 {.v = {200, 65, 0, 1}}};
Playback playback;
#define ONE ((Quad)0x3f800000)
const Basis basis = {
    .one.v = {1, 1, 1, 1},
    .identity.col = {ONE, ONE << 32, ONE << 64, ONE << 96}};

/* Scalar host substitutes for the shared vector helpers, scratchpad and
 * trigonometry. No assertion of identical VU rounding or instruction timing. */
void unit_matrix(Matrix *dst) { *dst = basis.identity; }
void prepend_matrix(Matrix *m, Matrix *parent) {
  Matrix out;
  for (int i = 0; i < 4; i++)
    vu_apply1((Vector *)&out.col[i], parent, (const Vector *)&m->col[i]);
  *m = out;
}
void project_vector(Vector *dst, Matrix *m, Vector *v) {
  Vector input = *v;
  vu_apply1(dst, m, &input);
}
void add_vector(Vector *a, Vector *b) { vu_translate(a, a, b); }
void multiply_vector(Vector *a, Vector *b) { vu_modulate(a, a, b); }
void translate_basis(Matrix *m, Vector *v) {
  for (int i = 0; i < 3; i++)
    m->f[3][i] += v->v[i];
}
void scale_basis(Matrix *m, Vector *v) {
  for (int i = 0; i < 3; i++)
    m->f[i][i] *= v->v[i];
}
void rotate_xy(Matrix *m, float angle) {
  m->f[0][0] = m->f[1][1] = cosf(angle);
  m->f[0][1] = sinf(angle);
  m->f[1][0] = -m->f[0][1];
}

_Static_assert(sizeof(Sprite) == 52, "key sprite size");

void sample_key(const void *a, const void *b, u16 from, u16 to, u16 time, void *out) {
  Keys k = {0};
  memcpy(&k.current.image, a, sizeof(Sprite));
  memcpy(&k.next.image, b, sizeof(Sprite));
  k.from = from;
  k.to = to;
  blend_key(&k, time, &k.output);
  memcpy(out, &k.output.image, sizeof(Sprite));
}

void bounds(const void *camera, float face, float half, short *out) {
  LayerInfo s = {0};
  memcpy(&s.keys.output.image, camera, sizeof(Sprite));
  for (int i = 0; i < 4; i++)
    corners[i] = (Vector){.v = {i & 1 ? half : -half, i & 2 ? 112 : -112, 0, 1}};
  measure_view(&s, 1, 1, face);
  out[0] = s.left;
  out[1] = s.right;
  out[2] = s.top;
  out[3] = s.bottom;
}

/* Ordinary scene pose in units relative to the centre. Caller supplies the
 * selected parent chain in order, including the root, and no hidden siblings. */
void project_chain(const void *camera, const u8 *chain, int count, float face, float *out) {
  Sprite p;
  Transform scene, oriented, parent, t;
  reset_transform(&scene);
  scene.local.scale.v[0] = 2;
  combine_matrix(&scene, 0);
  oriented = scene;
  oriented.world.m.f[0][0] *= face;
  memcpy(&p, camera, sizeof p);
  inverse_scale_transform(&parent, &p, face);
  append_transform(&parent, &scene);
  for (int i = 0; i < count; i++) {
    memcpy(&p, chain + i * sizeof p, sizeof p);
    sprite_transform(&t, &p);
    if (i && ((IconBits *)&p.b)[2].bit6)
      parent = oriented;
    out[2] = parent.world.m.f[0][0];
    out[3] = parent.world.m.f[1][0];
    combine_matrix(&t, &parent);
    parent = t;
  }
  out[0] = parent.world.m.f[3][0];
  out[1] = parent.world.m.f[3][1];
  for (int i = 0; i < 4; i++) {
    Vector v = {.v = {p.cx + (i & 1 ? p.u : 0), p.cy + (i & 2 ? p.v : 0), 0, 1}};
    transform_point(&parent.world.m, &v);
    out[4+2*i] = v.v[0];
    out[5+2*i] = v.v[1];
  }
}
