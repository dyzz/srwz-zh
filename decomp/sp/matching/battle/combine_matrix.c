#include "ee_math.h"

/* 002F4C20 */
void combine_matrix(Transform *t, Transform *parent) {
  EE_SCRATCH(MatrixScratch, s);
  const Vector *source;
  Transform *copy;
  copy_pose(&s->first, t);
  source = (const Vector *)&basis;
  s->shift.col[0] = s->scale.col[0] = source[2];
  s->shift.col[1] = s->scale.col[1] = source[3];
  s->shift.col[2] = s->scale.col[2] = source[4];
  s->scale.col[3] = source[5];
  s->shift.col[3] = s->first.local.translation;
  s->shift.col[3].v[3] = s->shift.col[0].v[0];
  s->scale.col[0].v[0] = s->first.local.scale.v[0];
  s->scale.col[1].v[1] = s->first.local.scale.v[1];
  s->scale.col[2].v[2] = s->first.local.scale.v[2];
  s->first.world.m.col[0] = s->scale.m.col[0];
  s->first.world.m.col[1] = s->scale.m.col[1];
  s->first.world.m.col[2] = s->scale.m.col[2];
  vu_rotate2(&s->first.world.m, &s->first.local.m);
  s->first.world.m.col[3] = s->shift.m.col[3];
  /* First compose the local axes, then include the parent if present. */
  if (parent) {
    source = (const Vector *)parent;
    copy = &s->parent;
    copy_pose(copy, (const Transform *)source);
    {
      Vector *dst, *b, *a;
      dst = &s->first.local.scale;
      b = &s->parent.local.scale;
      a = &s->first.local.scale;
      vu_modulate(dst, a, b);
    }
    {
      Vector *dst, *b, *a;
      dst = &s->first.local.translation;
      b = &s->parent.local.translation;
      a = &s->first.local.translation;
      vu_translate(dst, a, b);
    }
    vu_rotate2(&s->first.local.m, &s->parent.local.m);
    {
      Matrix *dst, *a, *b;
      dst = &s->first.world.m;
      a = &s->first.world.m;
      b = &s->parent.world.m;
      vu_apply4(dst, a, b);
    }
    {
      Vector *dst, *b, *a;
      dst = &s->first.world.rgba;
      b = &s->parent.world.rgba;
      a = &s->first.world.rgba;
      vu_modulate(dst, a, b);
    }
    s->first.world.flags.half[1] |= s->parent.world.flags.half[1];
  }
  copy_pose(t, &s->first);
}
