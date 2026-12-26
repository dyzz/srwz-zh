#include "menu.h"
extern Focus *next_focus(int);
extern void set_focus(Focus *);

/* 004175A0 */
int move_focus(Frame *input, int mode) {
  if (input->ids.data[3] & 0xf000) {
    Focus *item = 0;
    if (input->ids.data[3] & 0x1000)
      item = next_focus(0);
    else if (input->ids.data[3] & 0x4000)
      item = next_focus(1);
    else if (input->ids.data[3] & 0x8000)
      item = next_focus(2);
    else if (input->ids.data[3] & 0x2000)
      item = next_focus(3);
    if (item) {
      set_focus(item);
      if (item->id != 3 && item->id != 4)
        sound(5);
    }
  }
  return 0;
}
