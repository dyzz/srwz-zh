#include "ak.h"

/* 002EC020 */
void init_target_icon(Icon *ic) {
  Sprite *p = &ic->image;
  p->z = (int)target_depth;
  p->w = 0;
  p->cx = 128;
  p->u = 32;
  p->v = 24;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 56;
  p->m[3] = 13;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ic->bank = 16;
  ((IconBits *)&p->b)[3].bit4 = 1;
  ((IconBits *)&p->b)[3].bit5 = 1;
}

/* 002EC0D0 */
void reset_targets(TargetPanel *p) { p->state = 0; }

/* 002EC0E0 */
void init_targets(TargetPanel *p) {
  u32 i;
  reset_targets(p);
  p->time = 0;
  p->ticks[1] = 5;
  p->ticks[2] = 20;
  p->ticks[3] = 5;
  p->ticks[4] = 5;
  p->ticks[5] = 30;
  p->ticks[6] = 50;
  p->ticks[7] = 5;
  i = 0;
  do {
    p->items[i] = 0;
    i++;
  } while (i < 3);
  init_target_icon(&p->icon);
}

/* 002EC170 */
void locate_target_icon(TargetPanel *p, int arg, int id) {
  Sprite *im = &p->icon.image;
  im->du = target_uv[id][0];
  im->dv = target_uv[id][1];
  p->icon.right = im->du + 64;
  p->icon.bottom = im->dv + 48;
}

/* 002EC1C0 */
void show_targets(TargetPanel *p, int arg, int mode) {
  int i;
  p->time = 0;
  p->state = 1;
  for (i = 0; i < p->count; i++) {
    u8 v = (u8)actor_groups[front_side].team->color;
    p->items[i]->base.image.m[2] = (v / 16) + (v % 16) * 8;
  }
}

/* 002EC250 */
void step_targets(TargetPanel *p) {
  if (p->state) {
    p->time++;
    if (p->time >= p->ticks[p->state]) {
      p->time = 0;
      p->state++;
      if (p->state >= 8) {
        int i;
        p->state = 0;
        p->time = 0;
        for (i = 0; i < p->count; i++)
          p->items[i] = 0;
      }
    }
  }
}

#ifdef SRWZ_MAINLINE
/* 0043FCF0 */
const u16 target_uv[4][2] = {{24, 48}, {24, 0}, {88, 0}, {88, 48}};
#else
/* 004B3AA0 */
const u16 target_uv[4][2] = {{0, 112}, {0, 64}, {0, 160}, {0, 208}};
#endif
