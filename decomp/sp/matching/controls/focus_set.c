#include "menu.h"
extern Focus *focused_item;
extern int focus_x(Focus *);

/* 00416E00 */
void set_focus(Focus *item) {
  s16 x;
  if (focused_item)
    focused_item->active = 0;
  if (item) {
    if (item->on_focus && !(u8)item->on_focus()) {
      if (focused_item)
        focused_item->active = 1;
      return;
    }
    item->active = 1;
    focused_item = item;
  }
  x = focus_x(item);
  if (x < -320)
    set_background(0);
  else if (x > 320)
    set_background(1);
}
