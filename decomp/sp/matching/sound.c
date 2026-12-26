#include "menu.h"
extern void play_sound(u8), prepare_sound(void);

/* 003C1520 */
void sound(int n) { play_sound((u8)n); }

/* 003C1530 */
void accept_selection(void) { prepare_sound(); }
