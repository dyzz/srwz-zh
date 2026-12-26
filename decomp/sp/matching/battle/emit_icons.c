#include "ak.h"

/* 002FB9B0 */
void emit_tile(Renderer *r, Sprite *p, Transform *t) {
  u32 x = t->local.translation.v[0] + p->du,
      y = t->local.translation.v[1] + p->dv;
  r->output = draw_tile(r->output, ((Image *)p)->src, x, y);
}

/* 002FBA90 */
void emit_portrait(Renderer *r, Sprite *p, Transform *t) {
  Vector *q = (Vector *)t;
  u32 x = q[9].v[0], y = q[9].v[1], z = 32768.0f + q[9].v[2];
  r->output = draw_portrait(&portraits, r->output, x, y, z);
}
