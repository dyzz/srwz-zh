#include "sp.h"

/* 002F40E0 */
s8 remove_resource(Catalog *t, u8 bank, u8 slot) {
  s8(*indices)[4] = t->indices;
  s8 *p = &indices[bank][slot];
  s8 x = *p;
  if (x < 0)
    return -1;
  *p = -1;
  t->resources[x].header = 0;
  return *(s8 *)&t->resources[x].extra;
}
