#include "menu.h"
extern int draw_modal(int, int, int, int), draw_settings(int, int, int, int);
extern int draw_units(int, s16, s16, s16, int),
    draw_pilots(int, s16, s16, s16, int), draw_weapons(int, s16, s16, s16, int);
extern int draw_fourth(int, s16, s16, s16), draw_summary(int, int, int);

/* 00431300 */
int draw_panels(int cursor) {
  s16 x, y, z;
  s8 depth;
  if (viewer_state.actions == 1) {
    reset_focus();
    cursor = draw_modal(cursor, 0, 0, 30);
    emit_hint(70, 0, 0);
    pair_hints(7, 15);
  }
  if (!DEPTH && !viewer_state.options)
    return draw_settings(cursor, 0, 0, 5);
  x = 23;
  y = -6;
  z = 40;
  depth = 1;
  if (viewer_state.units == 1) {
    reset_focus();
    cursor = draw_units(cursor, x, y, z, depth == DEPTH);
    x -= 12;
    y += 14;
    z += 10;
    depth++;
    emit_hint(66, 0, 0);
  }
  if (viewer_state.pilots == 1) {
    reset_focus();
    if (depth == 1)
      y += 7;
    cursor = draw_pilots(cursor, x, y, z, depth == DEPTH);
    x -= 12;
    y += 14;
    z += 10;
    depth++;
    emit_hint(67, 0, 0);
  }
  if (viewer_state.weapons == 1) {
    reset_focus();
    if (depth == 1)
      y += 14;
    cursor = draw_weapons(cursor, x, y, z, depth == DEPTH);
    emit_hint(68, 0, 0);
  }
  if (viewer_state.mode_open == 1) {
    reset_focus();
    cursor = draw_fourth(cursor, x, y, z);
    emit_hint(69, 0, 0);
    if (!normal_viewer) {
      push_hint(4);
      push_hint(7);
    }
  }
  return draw_summary(cursor, 0, 0);
}
