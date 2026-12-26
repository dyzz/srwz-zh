#include "menu.h"
extern Focus *focused_item;

/* 00417800 */
int can_edit(void) { return focused_item != 0; }

/* 00417810 */
int focused_side(void) {
  if (!focused_item)
    return -1;
  if (focused_item->id & 128)
    return 1;
  return 0;
}

/* 00417840 */
int focused_row(void) {
  if (!focused_item)
    return 40;
  {
    if (focused_item->active == 0)
      return 40;
    else
      return (u8)(focused_item->id & ~128);
  }
}
