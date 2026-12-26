#include "ak.h"

/* 002F2EB0 */
void reset_data(void *ptr) {
  DataRef *d = ptr;
  if (d->block) {
    release_data(d);
    d->block = 0;
    d->offset = 0;
    d->base = 0;
  }
}

/* 002F2EF0 */
int map_bank(int mode, int n) {
  switch (mode) {
  case 0:
    return 1;
  case 1:
    switch (n) {
    case 0:
      return 1;
    case 1:
      return 3;
    }
  case 2:
    switch (n) {
    case 0:
      return 1;
    case 1:
      return 2;
    case 2:
      return 4;
    }
  }
  return 1;
}
