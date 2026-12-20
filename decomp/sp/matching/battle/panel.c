#include "ak.h"

/* 002EE890 */
void init_panel_icon(Icon *ic) {
  Sprite *p = &ic->image;
  p->w = 0;
  p->cx = -156;
  p->cy = -28;
  p->u = 312;
  p->v = 56;
  p->du = 0;
  p->dv = 200;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 81;
  p->m[3] = 5;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ic->depth = 16;
}

/* 002EE900 */
void reset_panel(Panel *p) {
  p->time = 0;
  p->state = 0;
}

/* 002EE910 */
void init_panel(Panel *p) {
  reset_panel(p);
  p->ticks[1] = 1;
  p->ticks[2] = 3;
  p->ticks[3] = 3;
  p->ticks[4] = 10;
  p->ticks[5] = 5;
  p->ticks[6] = 5;
  init_panel_icon(&p->icon);
}

/* 002EE970 */
void step_panel(Panel *p) {
  if (p->state) {
    p->time++;
    if (p->time >= p->ticks[p->state]) {
      p->time = 0;
      p->state++;
      if (p->state >= 7)
        p->state = 0;
    }
  }
}

/* 002EE9D0 */
void start_panel(Panel *p) {
  p->time = 0;
  p->state = 1;
}
