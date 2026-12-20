#include "ak.h"

/* 002ED030 */
int free_mark(Mark *m) {
  int i;
  for (i = 0; i < 6; i++)
    if (0 > m[i].id)
      return i;
  return -1;
}
