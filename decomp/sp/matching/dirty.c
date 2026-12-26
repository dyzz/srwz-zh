#include "menu.h"
extern u8 menu_dirty;

/* 00371750 */
void mark_menu_dirty(void) { menu_dirty = 1; }
