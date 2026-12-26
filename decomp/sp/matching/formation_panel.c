#include "menu.h"
typedef struct {
  int header[2];
  u8 choices[6];
  s8 selected;
  u8 pad;
} FormationPanel;
extern FormationPanel *formation_panel;
extern void *alloc_object(int);
extern FormationPanel *make_formation(FormationPanel *);
extern void setup_formation(FormationPanel *, s8), drop_formation(void *, int);
extern int paint_formation(FormationPanel *, int, s16, s16, s16),
    step_formation(void *, void *);

/* 0042BE00 */
void open_formation(s8 side) {
  FormationPanel *p = alloc_object(16);
  if (p)
    p = make_formation(p);
  formation_panel = p;
  setup_formation(formation_panel, side);
}

/* 0042BE50 */
int draw_formation(int cursor, s16 x, s16 y, s16 z) {
  cursor = paint_formation(formation_panel, cursor, x, y, z);
  return cursor;
}

/* 0042BE80 */
int tick_formation(void *input) {
  return step_formation(formation_panel, input);
}

/* 0042BE90 */
int formation_choice(void) {
  return formation_panel->choices[formation_panel->selected];
}

/* 0042BEB0 */
void close_formation(void) {
  if (formation_panel)
    drop_formation(formation_panel, 1);
  formation_panel = 0;
}
