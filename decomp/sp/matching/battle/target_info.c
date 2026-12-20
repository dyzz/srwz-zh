#include "ak.h"

/* 00307D10 */
void set_target_info(ActorInfo **src, TargetInfo **slots, Target *h, int i) {
  TargetInfo *dst = slots[i];
  dst->voice = (*src)->voice;
  {
    int a, b, c;
    a = (*src)->profile.value;
    c = h->values[1];
    b = h->values[0];
    dst->a[0] = a;
    dst->a[1] = b;
    dst->a[2] = c;
  }
  {
    int a, b, c;
    a = (*src)->profile.variant;
    b = h->values[2];
    c = h->values[3];
    dst->b[0] = a;
    dst->b[1] = b;
    dst->b[2] = c;
  }
}
