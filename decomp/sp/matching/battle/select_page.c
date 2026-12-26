#include "ak.h"

/* 002FE1A0 */
VramPage *select_page(PageTable *t, u8 bank, u8 group, u8 picture, u8 width) {
  /* Each table has its own last lookup and last allocation. A hit
   * does not move the allocation cursor. Width is measured in pages. */
  int start;
  int i;
  u8 span;
  unsigned pos;
  u8 selected = t->next;
  VramPage *p = &t->slot[selected];
  if (p->valid == 1 && p->bank == bank && p->group == group &&
      p->picture == picture)
    return p;
  {
    span = p->width < width ? width : p->width;
    pos = selected / span;
    pos = (pos + 1) * span;
  }
  if (pos >= 32)
    pos = 0;
  /* The aligned position is unsigned, the wrapped search starts
   * at a signed index. Retain both locals for register allocation. */
  start = pos;
  for (i = 0; i < 32; i += width) {
    int index = (i + start) & 31;
    p = &t->slot[index];
    if (p->valid == 1 && p->bank == bank && p->group == group &&
        p->picture == picture) {
      t->next = index;
      return p;
    }
  }
  /* Miss. Recompute alignment from the most recent allocation.
   * A newly allocated head remains invalid until the caller uploads. */
  {
    u8 prev = t->current;
    if (prev != selected) {
      p = &t->slot[prev];
      span = p->width < width ? width : p->width;
    }
    pos = prev / span;
    pos = (pos + 1) * span;
    if (pos >= 32)
      pos = 0;
  }
  for (i = 1; i < width; i++) {
    p = &t->slot[pos + i];
    p->valid = 2;
    p->bank = bank;
  }
  p = &t->slot[pos];
  p->bank = bank;
  p->group = group;
  p->picture = picture;
  p->valid = 0;
  p->width = width;
  t->next = pos;
  t->current = pos;
  return p;
}
