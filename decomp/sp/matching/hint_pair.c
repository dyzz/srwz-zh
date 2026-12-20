#include "menu.h"
extern u8 first_hint, second_hint;

/* 003718C0 */
void pair_hints(int id, int value) {
  if ((u8)id == 7)
    first_hint = value;
  else if ((u8)id == 8)
    second_hint = value;
}
