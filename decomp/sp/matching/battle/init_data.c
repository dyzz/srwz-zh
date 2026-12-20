#include "ak.h"

/* 002F2EA0 */
void init_data(void *data) {
  DataRef *d = data;
  d->block = 0;
  d->offset = 0;
  d->base = 0;
}
