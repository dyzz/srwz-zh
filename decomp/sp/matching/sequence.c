#include "sp.h"

/* 002F3DF0 */
void bind_seq(Cursor *c) {
  Item *item = &c->items[c->item];
  if (item->repeat)
    c->left = item->repeat;
  else
    c->left = 1;
  c->seqId = item->id;
  c->time = 0;
  c->seq = (Seq *)(c->res->base + c->res->offsets[c->seqId]);
}

/* 002F3E60 */
void reset_seq(Cursor *c) {
  c->group = &c->res->groups[c->groupId];
  c->items = &c->res->items[c->group->offset];
  c->item = 0;
  bind_seq(c);
}

/* 002F3EA0 */
void cursor_detach(Cursor *c) { c->res = 0; }
