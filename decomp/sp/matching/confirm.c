#include "sp.h"

/* 0042F990 */
int viewer_confirm(int cursor) {
  int err = validate(config, 0);
  sync_config(config);
  if (err) {
    sound(6);
    error_msg();
    pop();
  } else {
    sound(19);
    stop(audio);
    reset(0);
    viewer_state.start = 1;
  }
  return cursor;
}
