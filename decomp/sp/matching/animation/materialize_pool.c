#include "ak.h"

/* The 32-byte free list shares the sentinel pair with Bin. Its last two
 * words are the tag array and free count, with no cursor or index. */
typedef struct {
  Tag head, tail;
  Tag *tags;
  u32 free;
} FreePool;

/* 002E89C0. All three callers supply 1280 tags. As in the original, the
 * first and last items are distinct and the middle loop uses a byte stride. */
void materialize_pool(Bin *bin, void *tags, int capacity, int size,
                      void *storage) {
  FreePool *p = (FreePool *)bin;
  int i;
  u16 step = (u16)size;
  u8 *item = storage;
  int count = (u16)capacity;
  p->tags = tags;
  p->free = count;
  p->head.next = (Tag *)tags;
  p->head.prev = 0;
  p->tags[0].prev = &p->head;
  p->tags[0].next = &p->tags[1];
  p->tags[0].packet = storage;
  item = (u8 *)storage + step;
  for (i = 1; i < count - 1; i++) {
    p->tags[i].prev = &p->tags[i - 1];
    p->tags[i].next = &p->tags[i + 1];
    p->tags[i].packet = (void *)item;
    item = (u8 *)(item + step);
  }
  i = count - 1;
  p->tags[i].prev = &p->tags[i - 1];
  p->tags[i].next = &p->tail;
  p->tags[i].packet = (void *)item;
  p->tail.prev = &p->tags[i];
  p->tail.next = 0;
}
