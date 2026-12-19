#include "sp.h"

/* 002F4130 */
Resource *resource_lookup(Resource *table, u8 bank, u8 slot) {
  signed char index = ((signed char (*)[4])(table + 32))[bank][slot];
  if (index == -1)
    return 0;
  return table + index;
}
