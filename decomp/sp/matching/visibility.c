#include "sp.h"

/* 00431600 */
int menu_needs_background(u8 n) {
  switch (n) {
  case 3:
  case 4:
    return 0;
  default:
    return 1;
  }
}
