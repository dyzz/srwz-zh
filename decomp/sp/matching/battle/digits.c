#include "ak.h"

/* 002FDAA0 */
int split_digits(Digits *d, u32 amount) {
  int count = 0;
  d->value[0] = -1;
  d->value[1] = -1;
  d->value[2] = -1;
  d->value[3] = -1;
  d->value[4] = -1;
  d->value[5] = -1;
  do {
    d->value[count] = amount % 10;
    amount /= 10;
    count++;
  } while (amount && count < 6);
  return count;
}

/* 002FDB20 */
Digits *init_digits(Digits *d) {
  split_digits(d, 0);
  return d;
}
