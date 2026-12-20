#include "ak.h"

/* 002FD210 */
void clear_transform(Transform *t) {
  t->local.translation.v[0] = 0;
  t->local.translation.v[1] = 0;
  t->local.translation.v[2] = 0;
  t->local.translation.v[3] = 0;
  t->local.scale.v[0] = 1;
  t->local.scale.v[1] = 1;
  t->local.scale.v[2] = 1;
  t->local.scale.v[3] = 0;
  unit_matrix(&t->local.m);
  t->world.rgba.v[0] = 1;
  t->world.rgba.v[1] = 1;
  t->world.rgba.v[2] = 1;
  t->world.rgba.v[3] = 1;
  unit_matrix(&t->world.m);
  t->world.flags.half[1] = 0;
  t->world.flags.half[0] = 0;
}

/* 002FD280 */
void half_transform(Transform *t, float z) {
  t->local.translation.v[0] = 0;
  t->local.translation.v[1] = 0;
  t->local.translation.v[2] = z;
  t->local.translation.v[3] = 0;
  t->local.scale.v[0] = 0.5;
  t->local.scale.v[1] = 0.5;
  t->local.scale.v[2] = 1;
  t->local.scale.v[3] = 0;
  unit_matrix(&t->local.m);
  t->world.rgba.v[0] = 1;
  t->world.rgba.v[1] = 1;
  t->world.rgba.v[2] = 1;
  t->world.rgba.v[3] = 1;
  unit_matrix(&t->world.m);
  t->world.flags.half[1] = 0;
  t->world.flags.half[0] = 0;
}

/* 002FD2F0 */
void screen_transform(Transform *t) {
  t->local.translation.v[0] = 2048;
  t->local.translation.v[1] = 2048;
  t->local.translation.v[2] = 0;
  t->local.translation.v[3] = 0;
  t->local.scale.v[0] = 2;
  t->local.scale.v[1] = 1;
  t->local.scale.v[2] = 1;
  t->local.scale.v[3] = 0;
  unit_matrix(&t->local.m);
  t->world.rgba.v[0] = 1;
  t->world.rgba.v[1] = 1;
  t->world.rgba.v[2] = 1;
  t->world.rgba.v[3] = 1;
  unit_matrix(&t->world.m);
  t->world.flags.half[1] = 0;
  t->world.flags.half[0] = 0;
}
