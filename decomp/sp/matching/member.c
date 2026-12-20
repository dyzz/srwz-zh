#include "sp.h"

/* 0040F100 */
Entry *member(Team *team, s8 pos) {
  switch ((u8)pos) {
  case 0:
    return &team->member[0];
  case 1:
    return &team->member[1];
  case 2:
    return &team->member[2];
  case 3:
    return &team->member[3];
  case 4:
    return &team->member[4];
  case 6:
    return &team->member[5];
  }
  return &team->member[0];
}
