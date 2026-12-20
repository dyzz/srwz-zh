#include "menu.h"
extern void *backdrop;
extern int render_background(void *, int, int);
extern void select_background(void *, int);

/* 00423C00 */
int draw_background(int cursor, int mode) {
  background_changed = 0;
  overlay_changed = 0;
  return render_background(backdrop, cursor, mode);
}

/* 00423C20 */
void set_background(int mode) { select_background(backdrop, mode); }
