#include "ak.h"

/* 00307D70 */
int find_mark(Actors *side, u8 bank, u8 id) {
  int i;
  for (i = 0; i < 4; i++) {
    int n = side->actors[i].mark;
    if (n >= 0) {
      Mark *ptr = &marks[n];
      if (same_mark(ptr, bank, id))
        return i;
    }
  }
  return -1;
}

/* 00307E00 */
int find_empty(Actors *side) {
  int i;
  for (i = 0; i < 4; i++)
    if (0 > side->actors[i].mark)
      return i;
  return -1;
}

/* 00307E40 */
int find_extra(Actors *side) {
  int i;
  for (i = 0; i < 4; i++)
    if (side->actors[i].slot < 0 && !(0 > side->actors[i].mark))
      return i;
  return -1;
}
