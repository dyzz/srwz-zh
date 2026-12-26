#include "ak.h"

/* 0030C060 */
void exchange_layers(Battle *b) {
  if ((u8)!b->fade.state) {
    SceneLayer *l;
    Program *p;
    SceneLayer *next;
    int n;
    n = *params(b);
    next = LAYER(b, n + 1);
    l = LAYER(b, n);
    p = &l->script;
    p->count = 0;
    p->used = 0;
    p->current = 0;
    queue_op(p, 12, 0);
    queue_op(p, 15, 0);
    next->script.current++;
    l->hidden = 1;
    next->hidden = 0;
    b->script.current++;
  }
}
