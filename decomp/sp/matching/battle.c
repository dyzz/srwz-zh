#include "sp.h"

/* 002E9EE0 */
int battle_drive(int cursor, int *status) {
  gfx = cursor;
  *status = phase();
  gfx = finish(gfx);
  return gfx;
}
