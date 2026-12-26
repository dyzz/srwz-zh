#include "ak.h"

/* 002F4750 */
void reset_transform(Transform *t) {
  const Vector *b = (const Vector *)&basis;
  t->local.translation = b[0];
  t->local.scale = t->world.rgba = b[1];
  t->local.m.col[0] = t->world.m.col[0] = b[2].q;
  t->local.m.col[1] = t->world.m.col[1] = b[3].q;
  t->local.m.col[2] = t->world.m.col[2] = b[4].q;
  t->local.m.col[3] = t->world.m.col[3] = b[5].q;
  t->world.flags.q = 0;
}
