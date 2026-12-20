#include "ak.h"

/* 002ED570 */
void update_info(InfoBox *p) {
  p->widget.time = 0;
  p->widget.state = 1;
}

/* 002ED580 */
u8 step_widget(Widget *w) {
  if (w->state) {
    w->time++;
    if (w->time >= w->ticks[w->state]) {
      w->time = 0;
      w->state++;
      if (w->state >= 4) {
        w->state = 0;
        w->time = 0;
      }
    }
  }
  return w->state;
}

/* 002ED5F0 */
void init_digit(Icon *ic) {
  Sprite *p = &ic->image;
  p->w = 0;
  p->cx = 0;
  p->cy = 0;
  p->u = 48;
  p->v = 40;
  p->du = 0;
  p->dv = 16;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[3] = 1;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ic->depth = 16;
}

/* 002ED650 */
void display_amount(Primary *p, u32 amount, int kind) {
  /* The original shows units first. The last tick byte also
   * selects a palette using its two nibbles. */
  Digits digits;
  int i;
  p->amount = amount;
  p->kind = kind;
  init_digits(&digits);
  p->count = split_digits(&digits, p->amount);
  for (i = 0; i < p->count; i++)
    p->digits[i].image.du = digits.value[i] * 48;
  for (i = 0; i < p->count; i++) {
    u8 v = primary_ticks[p->kind][5];
    p->digits[i].image.m[2] = (v / 16) + (v % 16) * 8;
  }
}

/* 002ED740 */
u8 step_primary(Primary *p) {
  Widget *w = &p->widget;
  if (w->state) {
    w->time++;
    if (w->time >= primary_ticks[p->kind][w->state]) {
      w->time = 0;
      w->state++;
      if (w->state >= 5) {
        w->state = 0;
        w->time = 0;
      }
    }
  }
  return w->state;
}

/* 002ED7C0 */
void reset_primary(Primary *p) {
  p->widget.time = 0;
  p->widget.state = 0;
  p->count = 0;
}

/* 002ED7D0 */
void init_primary(Primary *p) {
  u32 i;
  reset_primary(p);
  for (i = 0; i < 6; i++)
    init_digit(&p->digits[i]);
}

/* 002ED820 */
void start_primary(Primary *p) {
  p->widget.state = 1;
  p->widget.time = 0;
}

/* 004B3CC0 */
const u8 primary_ticks[2][6] = {{0, 1, 12, 48, 5, 4}, {0, 21, 12, 48, 5, 5}};
