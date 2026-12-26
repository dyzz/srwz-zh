#include "ak.h"

/* 002EB900 */
void draw_notice_base(Notice *n, Transform *parent, u8 index, float amount) {
  Transform *t = &n->transforms[0];
  copy_transform(t, &panel_default);
  t->local.translation.v[0] = 164;
  t->local.translation.v[1] = notice_offsets[index].y;
  rotate_xy(&t->local.m, amount * n->angle);
  combine_matrix(t, parent);
  draw_node(&renderer, t, &n->base);
}

/* 002EBA10 */
void draw_notice_meters(Notice *n, Transform *parent, u8 index, float scale) {
  Transform *t = &n->transforms[1];
  copy_transform(&n->transforms[1], &panel_default);
  n->transforms[1].local.translation.v[0] = n->x;
  n->transforms[1].local.translation.v[1] = n->y + notice_offsets[index].y;
  n->transforms[1].local.scale.v[1] *= scale;
  combine_matrix(t, parent);
  draw_meter(&n->hp, &n->transforms[1]);
  draw_meter(&n->en, &n->transforms[1]);
}

/* 00487990 */
NoticeOffset notice_offsets[4] = {{-120, 36}, {-88, 28}, {-72, 20}, {-72, 20}};
