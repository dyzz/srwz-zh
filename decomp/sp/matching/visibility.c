#include "sp.h"

/* 00431600 */
int menu_needs_background(int n) {
  switch ((u8)n) {
  case 3:
  case 4:
    return 0;
  default:
    return 1;
  }
}
