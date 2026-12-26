#include "ak.h"

/* 002F4F10 */
void append_transform(Transform *t, Transform *parent) {
  Matrix scale, translate;
  unit_matrix(&t->world.m);
  unit_matrix(&translate);
  translate_basis(&translate, &t->local.translation);
  unit_matrix(&scale);
  scale_basis(&scale, &t->local.scale);
  prepend_matrix(&t->world.m, &translate);
  prepend_matrix(&t->world.m, &t->local.m);
  prepend_matrix(&t->world.m, &scale);
  multiply_vector(&t->local.scale, &parent->local.scale);
  add_vector(&t->local.translation, &parent->local.translation);
  prepend_matrix(&t->local.m, &parent->local.m);
  prepend_matrix(&t->world.m, &parent->world.m);
  multiply_vector(&t->world.rgba, &parent->world.rgba);
  t->world.flags.half[1] |= parent->world.flags.half[1];
}
