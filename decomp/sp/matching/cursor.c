#include "sp.h"

/* 002F3C70 */
void cursor_clear(Cursor *c) {
  c->res = 0;
  c->time = 0;
  c->seqId = 0;
}

/* 002F3C80 */
void cursor_attach(Cursor *c, Resource *r, u8 id) {
  c->res = r;
  c->id = id;
}
