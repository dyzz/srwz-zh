#include "ak.h"
#include "ee_math.h"

void unit_matrix(Matrix *dst) { *dst = basis.identity; }
void matrix_product(Matrix *dst, Matrix *a, Matrix *b) {
  Matrix tmp;
  for (int i = 0; i < 4; i++)
    vu_apply1((Vector *)&tmp.col[i], a, (const Vector *)&b->col[i]);
  *dst = tmp;
}
void project_vector(Vector *v, Matrix *m, Vector *src) { vu_apply1(v, m, src); }
void vector_add(Vector *dst, Vector *a, Vector *b) { vu_translate(dst, a, b); }
void vector_product(Vector *dst, Vector *a, Vector *b) { vu_modulate(dst, a, b); }
void vector_translate(Matrix *dst, Matrix *m, Vector *t) {
  *dst = *m;
  for (int i = 0; i < 3; i++)
    dst->f[3][i] += t->v[i];
}
void copy_data(void *dst, void *src, int n) { __builtin_memcpy(dst, src, n); }
GsPair *upload_block(GsPair *out, int p, int w, int type, void *tex, int q, int x, int y, int ww,
                     int hh) {
  return out;
}
GsPair *gif_tag(GsPair *q, u64 list, int count, int flg, int prim, int pre, int eop, int loops) {
  q->value =
      (u64)count << 60 | (u64)flg << 58 | (u64)prim << 47 | (u64)pre << 46 | eop << 15 | loops;
  q->reg = list;
  return q + 1;
}
GsPair *gif_ad(GsPair *q, u64 reg, u64 val) {
  q->value = val;
  q->reg = reg;
  return q + 1;
}
GsPair *gif_rgba(GsPair *q, int a, int b, int c, int d) {
  q->value = (u64)a | ((u64)b << 32);
  q->reg = (u64)c | ((u64)d << 32);
  return q + 1;
}
GsPair *gif_xyz(GsPair *q, int x, int y, int z, int a) { return gif_rgba(q, 16 * x, 16 * y, z, 0); }
GsPair *gif_uv(GsPair *q, int u, int v) { return gif_rgba(q, u * 16, v * 16, 0, 0); }
u32 run_frame(void) {
  renderer.output = (GsPair *)0x30519950u;
  read_playback(&playback);
  return battle_tick(&active_battle);
}
