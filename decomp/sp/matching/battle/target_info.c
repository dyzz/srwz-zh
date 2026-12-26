#include "ak.h"

/* 00307D10 */
void set_target_info(ActorInfo **src, TargetInfo **slots, Target *h, int i) {
  TargetInfo *dst = slots[i];
  dst->face.unit_id = (*src)->unit_id;
  {
    int a, b, c;
    a = (*src)->profile.max_hp;
    c = h->values[1];
    b = h->values[0];
    dst->hp.maximum = a;
    dst->hp.from = b;
    dst->hp.to = c;
  }
  {
    int a, b, c;
    a = (*src)->profile.max_en;
    b = h->values[2];
    c = h->values[3];
    dst->en.maximum = a;
    dst->en.from = b;
    dst->en.to = c;
  }
}
