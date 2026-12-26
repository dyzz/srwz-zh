#include "sp.h"

/* 002FFC20 */
int tick_layer(Pass *p, u8 *layer, u8 *owner) {
  if (p->c->time == p->c->seq->duration - 1 && owner == layer) {
#ifdef SRWZ_MAINLINE
    if (p->busy || layer[4373])
#else
    if (p->busy || layer[4357])
#endif
      return 0;
    return sequence_advance(p->c, p->delta);
  }
  return sequence_advance(p->c, p->delta);
}
