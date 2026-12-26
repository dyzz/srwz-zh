#include "ak.h"

/* 002EC2F0 */
void draw_target_b(TargetPanel *p, Transform *parent, u8 index) {
  float amount;
  u8 slot, stagger;
  int i;
  /* Slot is only read in the staggered path. The original leaves a3
   * unspecified in other states. Keep the native test input defined. */
#if !defined(__MWERKS__)
  slot = 0;
#endif
  if (!p->state)
    return;
  switch (p->state) {
  case 1:
    stagger = 1;
    slot = p->time / 2;
    amount = (float)(u32)(u8)(p->time % 2) / 2.0f;
    break;
  case 2:
  case 3:
    amount = 1;
    stagger = 0;
    break;
  case 4:
    amount = 1.0f - (float)(u32)p->time / (float)(u32)p->ticks[p->state];
    stagger = 0;
    break;
  default:
    return;
  }
  for (i = 1; i < p->count; i++)
    draw_notice_effects(p->items[i], parent, stagger, amount, slot, index);
}
