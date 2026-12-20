#include "menu.h"
extern u8 hidden_hints[];

/* 00371840 */
void push_hint(int id) { hidden_hints[(u8)id] = 0; }
