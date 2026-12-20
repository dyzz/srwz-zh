#include "menu.h"
extern int key_group, key_owner;
extern u8 keys_enabled, view_key;
extern s16 key_timer;
extern void init_hints(void);

/* 00414D30 */
void init_input(void) {
  key_group = 0;
  keys_enabled = 1;
  key_owner = 0;
  view_key = 0;
  key_timer = 0;
  init_hints();
}
