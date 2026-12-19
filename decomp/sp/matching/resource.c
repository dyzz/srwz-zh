#include "sp.h"

/* 002F4130 */
Resource *resource_lookup(Catalog *t, u8 bank, u8 slot) {
  s8 index = t->indices[bank][slot];
  if (index == -1)
    return 0;
  return t->resources + index;
}
