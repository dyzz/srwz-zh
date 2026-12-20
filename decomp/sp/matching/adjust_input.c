#include "menu.h"
extern int edit_repeat, held_frames(int);

/* 0042CAF0 */
int read_adjustment(Frame *input) {
  u16 keys;
  edit_repeat++;
  if (edit_repeat < 9)
    return 0;
  if (!input->ids.data[1]) {
    if (held_frames(16) > 3)
      return 0;
  }
  keys = input->ids.data[3] & ~8;
  if (keys == 32)
    return 1;
  if (keys == 64)
    return -1;
  if (keys == 128)
    return 2;
  return 0;
}
