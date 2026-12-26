#include "menu.h"
extern void *actions_panel;
extern void *alloc_object(int), *make_actions(void *);
extern void drop_actions(void *, int), setup_actions(void *, s8, int),
    before_actions(void);
extern int step_actions(void *, void *),
    paint_actions(void *, int, int, int, int);

/* 0042E970 */
void open_actions(s8 side, int n) {
  void *p = alloc_object(36);
  if (p)
    p = make_actions(p);
  actions_panel = p;
  setup_actions(actions_panel, side, n);
}

/* 0042E9D0 */
int draw_modal(int cursor, int x, int y, int z) {
  before_actions();
  return paint_actions(actions_panel, cursor, x, y, z);
}

/* 0042EA40 */
int tick_actions(void *input) { return step_actions(actions_panel, input); }

/* 0042EA50 */
void close_actions(void) {
  if (actions_panel)
    drop_actions(actions_panel, 1);
  actions_panel = 0;
}
