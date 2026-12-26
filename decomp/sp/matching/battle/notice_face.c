#include "ak.h"

/* 002EAF60 */
void init_notice_face(NoticeFace *f) {
  f->type = 2;
#ifdef SRWZ_MAINLINE

#else
  f->ready = 0;
  f->flag = 0;
#endif
}

/* 002EAF80 */
void draw_notice_face(Notice *n, Transform *parent, u8 index) {

  copy_transform(&n->transforms[3], &panel_default);
  n->transforms[3].local.translation.v[0] = n->x;
  n->transforms[3].local.translation.v[1] = n->y + notice_offsets[index].y;
#ifdef SRWZ_MAINLINE

#else
  if (n->face.ready && n->face.flag)
    n->transforms[3].local.translation.v[1] += 8 - (next_random() & 15);
#endif
  combine_matrix(&n->transforms[3], parent);
  draw_node(&renderer, &n->transforms[3], &n->face);
}
