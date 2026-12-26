#include "ee_math.h"

/* Preserve the address of the local integer vector. */
#if defined(__MWERKS__) && !defined(SP_DEFAULT_PROPAGATION)
#pragma opt_propagation off
#endif

/* 002F47B0 */
void apply_color(Transform *t, Sprite *p) {
  Vector src;
  int *ch = src.i;
  Vector *dst = &t->world.rgba;
  ch[0] = p->color[0];
  ch[1] = p->color[1];
  ch[2] = p->color[2];
  ch[3] = p->color[3];
  vu_normalize_color(dst, ch, 128.0f);
}

#if defined(__MWERKS__) && !defined(SP_DEFAULT_PROPAGATION)
#pragma opt_propagation reset
#endif
