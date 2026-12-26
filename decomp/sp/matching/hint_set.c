#include "menu.h"
extern void build_hint(int, int, int, int);

/* 003715A0 */
void emit_hint(int id, int x, int y) { build_hint(id, -1, x, y); }
