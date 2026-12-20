#include "menu.h"
extern short text_origin[2];
extern void commit_origin(void);

/* 0033AE10 */
void clear_text_origin(void) {
  text_origin[0] = 0;
  text_origin[1] = 0;
  commit_origin();
}
