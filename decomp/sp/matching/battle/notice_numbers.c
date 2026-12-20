#include "ak.h"

/* 002EB380 */
void draw_small_number(Notice *n, int index) {
  Sprite *p = &n->extra[0].image;
  p->dv = index * 24;
  p->cx = -100;
  p->cy = n->count * 32;
  duplicate_number(n);
  n->active = 1;
}

/* 002EB480 */
void draw_alt_number(Notice *n, int index) {
  Sprite *p = &n->extra[0].image;
  p->dv = (index + 8) * 24;
  p->cx = -100;
  p->cy = n->count * 32;
  duplicate_number(n);
  n->active = 1;
}

/* 002EB580 */
void draw_target_number(Notice *n, int index) {
  Sprite *p = &n->extra[0].image;
  p->dv = index * 24;
  p->cy = 0;
  duplicate_number(n);
  n->active = 1;
}

/* 002EB670 */
void draw_other_number(Notice *n, int index) {
  Sprite *p = &n->extra[0].image;
  p->dv = (index + 8) * 24;
  p->cy = 0;
  duplicate_number(n);
  n->active = 1;
}
