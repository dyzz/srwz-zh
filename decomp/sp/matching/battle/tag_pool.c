#include "ak.h"

/* 002E8CF0 */
void init_bin(Bin *b, Bin *pool) {
  b->head.next = &b->tail;
  b->tail.prev = &b->head;
  b->head.prev = 0;
  b->tail.next = 0;
  b->pool = pool;
  b->count = 0;
  b->index = 0;
  b->cache.cursor = 0;
}

/* 002E8D20 */
Tag *reserve_tags(Bin *b, u16 wanted) {
  s16 i = 0;
  Tag *last;
  Tag *first;
  Bin *pool;
  pool = b->pool;
  last = pool->head.next;
  first = last;
  while (1) {
    if (last == &pool->tail)
      script_error(no_tags, pool->cache.free, wanted);
    i++;
    if (i == wanted)
      break;
    last = last->next;
  }
  b->count += i;
  if (i > 0) {
    b->tail.prev->next = pool->head.next;
    pool->head.next->prev = b->tail.prev;
    last->next->prev = &pool->head;
    pool->head.next = last->next;
    b->tail.prev = last;
    last->next = &b->tail;
  }
  if (!b->cache.cursor) {
    b->cache.cursor = b->head.next;
    b->index = 0;
  }
  pool->cache.free -= (u16)wanted;
  return first;
}

/* 002E8E40 */
void clear_bin(Bin *b) {
  Bin *pool = b->pool;
  if (b->head.next != &b->tail) {
    b->tail.prev->next = pool->head.next;
    pool->head.next->prev = b->tail.prev;
    pool->head.next = b->head.next;
    b->head.prev = &pool->head;
    b->head.next = &b->tail;
    b->tail.prev = &b->head;
    pool->cache.free += b->count;
    b->count = 0;
    b->cache.cursor = 0;
  }
}
