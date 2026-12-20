#include "ak.h"

/* 002FD370 */
void multiply_vector(Vector *a, Vector *b) {
  lhs_vector = a;
  rhs_vector = b;
  a = lhs_vector;
  vector_product(a, a, rhs_vector);
}

/* 002FD3A0 */
void add_vector(Vector *a, Vector *b) {
  lhs_vector = a;
  rhs_vector = b;
  a = lhs_vector;
  vector_add(a, a, rhs_vector);
}

/* 002FD3D0 */
void rotate_xy(Matrix *m, float angle) {
  Vector s, c;
  float period, f;
  scratch_period = 6.283185307f;
  scratch_angle = angle;
  period = scratch_period;
  f = scratch_angle;
  if (!(f <= period)) {
    scratch_count = f / period;
    scratch_turns = scratch_count * scratch_period;
    scratch_angle = scratch_angle - scratch_turns;
  } else if (f < -period) {
    scratch_count = -f / period;
    scratch_turns = scratch_count * scratch_period;
    scratch_angle = scratch_angle + scratch_turns;
  }
  f = scratch_angle;
  if (!(f <= 3.141592654f))
    scratch_angle = f - scratch_period;
  f = scratch_angle;
  if (f < -3.141592654f)
    scratch_angle = f + scratch_period;
  sincos_xy(scratch_angle, s.v, c.v);
  {
    Vector *v = (Vector *)m;
    v[0].v[0] = v[1].v[1] = c.v[0];
    v[0].v[1] = s.v[0];
    v[1].v[0] = -s.v[0];
  }
}

/* 002FD590 */
void translate_basis(Matrix *m, Vector *v) {
  offset_vector = v;
  vector_translate(m, m, offset_vector);
}

/* 002FD5B0 */
void scale_basis(Matrix *m, Vector *v) {
  Matrix *tmp = (Matrix *)0x70000050;
  Vector *col = (Vector *)tmp;
  unit_matrix(tmp);
  col[0].v[0] = v->v[0];
  col[1].v[1] = v->v[1];
  col[2].v[2] = v->v[2];
  {
    Matrix *dst;
    rotation_matrix = m;
    dst = rotation_matrix;
    matrix_product(dst, dst, tmp);
  }
}
