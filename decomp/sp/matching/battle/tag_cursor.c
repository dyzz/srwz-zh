#include "ak.h"

/* 002E8EB0 */
void *bin_at(Bin *b, u16 index) {
  Tag *cur = b->cache.cursor;
  if (index < b->index) {
    while (b->index > index) {
      cur = cur->prev;
      b->index--;
      b->cache.cursor = cur;
    }
  } else {
    while (b->index < index) {
      cur = cur->next;
      if (cur == &b->tail)
        script_error(bad_tag, tag_source, 368);
      b->index++;
      b->cache.cursor = cur;
    }
  }
  return cur->packet;
}
