#include "ak.h"

/* 002EC9B0 */
void update_meters(TargetPanel *p, u8 ready, float fraction) {
  int i;
  for (i = 0; i < p->count; i++) {
    Notice *n = p->items[i];
    tick_meter(&n->hp, fraction);
    tick_meter(&n->en, fraction);
    n->face.ready = ready;
  }
}
