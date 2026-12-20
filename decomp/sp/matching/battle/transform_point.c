#include "ee_math.h"

/* 002FD630 */
void transform_point(Matrix *m, Vector *v) {
  v->v[3] = 1.0f;
  vu_apply1(v, m, v);
}
