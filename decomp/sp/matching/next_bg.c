#include "menu.h"
extern void *backdrop;
extern void cycle_background(void *);

/* 00423C70 */
void change_background(void) { cycle_background(((void **)backdrop)[9]); }
