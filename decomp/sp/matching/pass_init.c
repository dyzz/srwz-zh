#include "sp.h"

/* 002FFBF0 */
void pass_init(Pass *x, Cursor *c, int *layer, void *entry) {
  x->c = c;
  x->layer = layer;
  x->data = layer[261];
  x->entry = entry;
  x->busy = 0;
  x->delta = 1;
}
