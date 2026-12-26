#include "menu.h"

/* 0040EE90 */
int populated(Entry *entry) {
  if (entry->key.id.unit == -1)
    return 0;
  if (entry->pilots[0].id.unit == -1)
    return 0;
  return 1;
}
