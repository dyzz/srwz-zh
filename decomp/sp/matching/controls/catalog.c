#include "sp.h"
extern Resource *resource_at(Catalog *, u8);
void init_catalog(Catalog *t) {
  int i, j;
  for (i = 0; i < 12; i++) {
    for (j = 0; j < 4; j++)
      t->indices[i][j] = -1;
  }
  for (i = 0; i < 32; i++)
    resource_at(t, i)->header = 0;
}
