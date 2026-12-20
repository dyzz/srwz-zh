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

/* 004B3A70 */
const NoticeBadge notice_badges[6] = {{64, 64, 9, 0},   {64, 96, 10, 0},
                                      {64, 128, 11, 0}, {64, 160, 12, 0},
                                      {64, 192, 13, 0}, {64, 224, 14, 0}};
