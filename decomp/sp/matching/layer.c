#include "sp.h"

/* 002FFC20 */
int tick_layer(Pass *p, u8 *layer, u8 *owner) {
  if (p->c->time == p->c->seq->duration - 1 && owner == layer) {
    if (p->busy || layer[4357])
      return 0;
    return sequence_advance(p->c, p->delta);
  }
  return sequence_advance(p->c, p->delta);
}
