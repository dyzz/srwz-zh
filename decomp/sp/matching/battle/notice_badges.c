#include "ak.h"

/* 002EB200 */
void add_notice(Notice *n, int row) {
  Sprite *p = &n->top[n->count].image;
  u8 color;
  p->cy = n->count * 32;
  color = notice_badges[row].color;
  p->m[2] = (color / 16) + (color % 16) * 8;
  p->du = notice_badges[row].u;
  p->dv = notice_badges[row].v;
  {
    Sprite *next = &n->middle[n->count].image;
    next->cy = n->count * 32;
  }
  n->count++;
}

/* 002EB2B0 */
void add_target_notice(Notice *n, int row) {
  Sprite *p = &n->top[n->count].image;
  u8 color;
  p->cx = (2 - n->count) * 40 - 56;
  p->cy = -24;
  color = notice_badges[row].color;
  p->m[2] = (color / 16) + (color % 16) * 8;
  p->du = notice_badges[row].u;
  p->dv = notice_badges[row].v;
  {
    Sprite *next = &n->middle[n->count].image;
    next->cx = p->cx;
    next->cy = p->cy;
  }
  n->count++;
}

#ifdef SRWZ_MAINLINE
/* 0043FCC0 */
const NoticeBadge notice_badges[6] = {{56, 144, 9, 0},  {56, 176, 10, 0},
                                      {56, 208, 11, 0}, {88, 144, 12, 0},
                                      {88, 176, 13, 0}, {88, 208, 14, 0}};
#else
/* 004B3A70 */
const NoticeBadge notice_badges[6] = {{64, 64, 9, 0},   {64, 96, 10, 0},
                                      {64, 128, 11, 0}, {64, 160, 12, 0},
                                      {64, 192, 13, 0}, {64, 224, 14, 0}};
#endif
