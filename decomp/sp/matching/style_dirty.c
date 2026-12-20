#include "menu.h"
extern int text_dirty;

/* 0013B730 */
void mark_text_dirty(void) { text_dirty = 1; }
