#include "ak.h"

/* 002EB760 */
void extra_notice(Notice *n, int row) {
  Sprite *p = &n->bottom[n->count].image;
  p->du = 320;
  p->dv = row * 24;
  p->cy = n->count * 32;
  add_notice(n, 2);
}

/* 002EB7A0 */
void id_notice(Notice *n, int row) {
  Sprite *p = &n->bottom[n->count].image;
  p->du = 160;
  p->dv = row * 24;
  p->cy = n->count * 32;
  add_notice(n, 1);
}

/* 002EB7E0 */
void bank_notice(Notice *n, int row) {
  Sprite *p = &n->bottom[n->count].image;
  p->du = 0;
  p->dv = row * 24;
  p->cy = n->count * 32;
  add_notice(n, 0);
}

/* 002EB820 */
void form_notice(Notice *n, int row) {
  Sprite *p = &n->bottom[n->count].image;
  p->du = 0;
  p->dv = (row + 3) * 24;
  p->cy = n->count * 32;
  add_notice(n, 5);
}

/* 002EB860 */
void special_notice(Notice *n) {
  Sprite *p = &n->bottom[n->count].image;
  p->du = 0;
  p->dv = 48;
  p->cy = n->count * 32;
  add_notice(n, 3);
}

/* 002EB890 */
void place_notice(Notice *n, int id) {
  const NoticePose *p = &notice_poses[id];
  n->base.image.du = p->u;
  n->base.image.dv = p->v;
  n->base.image.u = p->width;
  n->base.image.v = p->height;
  n->base.image.cx = p->cx;
  n->angle = p->angle;
  n->x = p->x;
  n->y = p->y;
  n->active = 0;
  n->count = 0;
}

/* 004B3A20 */
const NoticePose notice_poses[3] = {
    {256, 0, 128, 88, -128, 0, 1.74533f, 64, 24},
    {152, 0, 104, 128, -104, 0, -1.5708f, 84, 48},
    {288, 88, 96, 168, -96, 0, -0.7854f, 84, 72}};
