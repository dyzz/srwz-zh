#include "ak.h"

/* 002F4810 */
void sprite_transform(Transform *t, Sprite *p) {
  reset_transform(t);
  t->local.translation.v[0] = p->x;
  t->local.translation.v[1] = p->y;
  t->local.translation.v[2] = p->z;
  t->local.scale.v[0] = p->sx / 4096.0f;
  t->local.scale.v[1] = p->sy / 4096.0f;
  apply_color(t, p);
  t->world.flags.half[1] = 0;
  t->world.flags.half[0] = 0;
  if (p->rot)
    rotate_xy(&t->local.m, 6.283185307f * (p->rot / 1474560.0f));
}

/* 002F4900 */
void facing_transform(Transform *t, Sprite *p, float facing) {
  reset_transform(t);
  t->local.translation.v[0] = p->x * facing;
  t->local.translation.v[1] = p->y;
  t->local.translation.v[2] = p->z;
  t->local.scale.v[0] = p->sx / 4096.0f;
  t->local.scale.v[1] = p->sy / 4096.0f;
  apply_color(t, p);
  t->world.flags.half[1] = 0;
  t->world.flags.half[0] = 0;
  if (p->rot)
    rotate_xy(&t->local.m, 6.283185307f * (p->rot * facing / 1474560.0f));
}

/* 002F4A00 */
void inverse_scale_transform(Transform *t, Sprite *p, float facing) {
  reset_transform(t);
  t->local.translation.v[0] = -p->x;
  t->local.translation.v[1] = -p->y;
  t->local.translation.v[2] = -p->z;
  t->local.scale.v[0] = 4096.0f * facing / p->sx;
  t->local.scale.v[1] = 4096.0f / p->sy;
  apply_color(t, p);
  t->world.flags.half[1] = 0;
  t->world.flags.half[0] = 0;
  if (p->rot)
    rotate_xy(&t->local.m, 6.283185307f * (-p->rot / 1474560.0f));
}

/* 002F4B10 */
void inverse_view_transform(Transform *t, Sprite *p, float facing) {
  reset_transform(t);
  t->local.translation.v[0] = -p->x * facing;
  t->local.translation.v[1] = -p->y;
  t->local.translation.v[2] = -p->z;
  t->local.scale.v[0] = 4096.0f / p->sx;
  t->local.scale.v[1] = 4096.0f / p->sy;
  apply_color(t, p);
  t->world.flags.half[1] = 0;
  t->world.flags.half[0] = 0;
  if (p->rot)
    rotate_xy(&t->local.m, 6.283185307f * (-p->rot * facing / 1474560.0f));
}
