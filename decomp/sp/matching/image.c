#include "sp.h"

/* 002F4170 */
void image_init(Image *x, int src) {
  x->src = src;
  x->enabled = 1;
  x->sx = 4096.f;
  x->sy = 4096.f;
  x->rotation = 0;
  x->a = 0;
  x->b = 0;
  x->d = 0;
  x->aux = 0;
  x->extra = 0;
}

/* 002F41B0 */
void image_tint(Image *x, s16 c, int data) {
  x->col[0] = 128;
  x->col[1] = 128;
  x->col[2] = 128;
  x->col[3] = 128;
  x->c = c;
  x->data = data;
}

/* 002F41D0 */
void sprite_init(Sprite *x) {
  x->sx = 4096.f;
  x->sy = 4096.f;
  x->rot = 0;
  x->color[0] = 128;
  x->color[1] = 128;
  x->color[2] = 128;
  x->color[3] = 128;
  x->x = 0;
  x->y = 0;
  x->z = 0;
  x->w = 0;
  x->cx = 0;
  x->cy = 0;
  x->u = 8;
  x->v = 8;
  x->du = 0;
  x->dv = 0;
  x->m[0] = 68;
  x->m[1] = 0;
  x->m[2] = 0;
  x->m[3] = 0;
  x->m[4] = 0;
  x->m[5] = 0;
  x->m[6] = 0;
  x->m[7] = 0;
  x->a = 0;
  x->b = 0;
}

/* 002F4250 */
void effect_init(Sprite *x, int sx, int sy, s16 z) {
  x->sx = sx;
  x->sy = sy;
  x->rot = 0;
  x->color[0] = 128;
  x->color[1] = 128;
  x->color[2] = 128;
  x->color[3] = 128;
  x->x = 0;
  x->y = 0;
  x->z = z;
  x->w = 0;
  x->cx = -64;
  x->cy = -64;
  x->u = 128;
  x->v = 128;
  x->du = 0;
  x->dv = 0;
  x->m[0] = 66;
  x->m[1] = 0;
  x->m[2] = 57;
  x->m[3] = 5;
  x->m[4] = 0;
  x->m[5] = 0;
  x->m[6] = 0;
  x->m[7] = 0;
  x->a = 0;
  x->b = 0;
}
