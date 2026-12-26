#include "ak.h"

/* 0030CFA0 */
void drop_layers(Battle *b) {
  int i;
  for (i = 0; i < b->layerCount; i++) {
    Program *p = &LAYER(b, i)->script;
    p->count = 0;
    p->used = 0;
    p->current = 0;
    queue_op(p, 12, 0);
    queue_op(p, 0, 0);
    release_bank(&renderer, 2);
    release_bank(&renderer, 3);
    release_bank(&renderer, 4);
    release_bank(&renderer, 5);
    release_bank(&renderer, 6);
  }
  b->script.current++;
}
