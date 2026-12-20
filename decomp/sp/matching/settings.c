#include "menu.h"
extern s16 settings_hint;
extern int edit_repeat;
extern void prepare_settings(void), change_background(void);
extern int move_focus(Frame *, int);
extern int focused_row(void), toggle_side_actions(void *, s8),
    read_adjustment(Frame *);
extern int can_edit(void), focused_side(void);
extern void clear_position(void *, s8, int);
extern int adjust_track(void *, int), adjust_team(void *, s8, int),
    adjust_unit(void *, s8, s8, int), adjust_pilot(void *, s8, s8, s8, int),
    adjust_slot(void *, s8, s8, int);
extern void adjust_mode(void *, s8, s8, int), adjust_formation(void *, s8, int);
extern void undo_settings(void *), redo_settings(void *);
extern int toggle_member(void *, s8, s8, s8),
    toggle_support(void *, s8, s8, s8), toggle_extra(void *, s8, s8, s8);
#define HELD viewer_input->ids.data[0]
#define PRESSED viewer_input->ids.data[1]
#define REPEAT viewer_input->ids.data[3]
static inline void confirm_adjustment(void) {
  sound(19);
  reset(1);
}
static inline void clear_member(int pos) {
  clear_position(config, SIDE, pos);
  sound(6);
  reset(1);
}
static inline void toggle_actions(s8 side) {
  if (toggle_side_actions(config, side)) {
    accept_selection();
    sound(5);
  } else
    accept_selection();
}

/* 0042EB20 */
int settings_handler(int cursor) {
  int row;
  emit_hint(settings_hint, -40, 196);
  pair_hints(7, 15);
  prepare_settings();
  row = focused_row();
  if (HELD == 64 && PRESSED == 64) {
    menu_push(2);
    sound(19);
    return cursor;
  }
  if (normal_viewer == 1) {
    switch ((u8)row) {
    case 3:
      if (REPEAT == 32 || REPEAT == 0x8000) {
        set_background(0);
        return cursor;
      }
      break;
    case 4:
      if (REPEAT == 32 || REPEAT == 0x2000) {
        set_background(1);
        return cursor;
      }
      break;
    }
    if (PRESSED == 1) {
      if (HELD == 1)
        toggle_actions(0);
      return cursor;
    }
    if (PRESSED == 2) {
      if (HELD == 2)
        toggle_actions(1);
      return cursor;
    }
  }
  if (REPEAT & 0xf000) {
    move_focus(viewer_input, 1);
    return cursor;
  }
  if (HELD & 8) {
    int delta = (s16)read_adjustment(viewer_input);
    if (!delta)
      return cursor;
    if (!(u8)can_edit())
      return cursor;
    SIDE = focused_side();
    if (delta == 2) {
      SIDE = focused_side();
      switch ((u8)row) {
      case 12:
      case 13:
      case 14:
      case 15:
      case 16:
        clear_member(1);
        break;
      case 17:
      case 18:
      case 19:
      case 20:
      case 21:
        clear_member(2);
        break;
      case 22:
        clear_member(3);
        break;
      case 26:
        clear_member(4);
        break;
      }
    } else {
      switch ((u8)row) {
      case 1:
        if (adjust_track(config, delta))
          confirm_adjustment();
        break;
      case 39:
        if (adjust_team(config, SIDE, delta))
          confirm_adjustment();
        break;
      case 5:
      case 6:
        if (adjust_unit(config, SIDE, 0, delta))
          confirm_adjustment();
        break;
      case 7:
        if (adjust_pilot(config, SIDE, 0, 0, delta))
          confirm_adjustment();
        break;
      case 8:
        if (adjust_pilot(config, SIDE, 0, 1, delta))
          confirm_adjustment();
        break;
      case 9:
        if (adjust_slot(config, SIDE, 0, delta))
          confirm_adjustment();
        break;
      case 10:
        adjust_mode(config, SIDE, 0, delta);
        confirm_adjustment();
        break;
      case 12:
      case 14:
        if (adjust_unit(config, SIDE, 1, delta))
          confirm_adjustment();
        break;
      case 17:
      case 19:
        if (adjust_unit(config, SIDE, 2, delta))
          confirm_adjustment();
        break;
      case 13:
        if (adjust_pilot(config, SIDE, 1, 0, delta))
          confirm_adjustment();
        break;
      case 15:
        if (adjust_pilot(config, SIDE, 1, 1, delta))
          confirm_adjustment();
        break;
      case 18:
        if (adjust_pilot(config, SIDE, 2, 0, delta))
          confirm_adjustment();
        break;
      case 20:
        if (adjust_pilot(config, SIDE, 2, 1, delta))
          confirm_adjustment();
        break;
      case 16:
        adjust_mode(config, SIDE, 1, delta);
        confirm_adjustment();
        break;
      case 21:
        adjust_mode(config, SIDE, 2, delta);
        confirm_adjustment();
        break;
      case 11:
        adjust_formation(config, SIDE, delta);
        confirm_adjustment();
        break;
      }
    }
    return cursor;
  }
  edit_repeat = 0;
  if (PRESSED & 0x200) {
    if ((u8)can_undo(config) == 1) {
      sound(5);
      undo_settings(config);
      return cursor;
    }
  } else if (PRESSED & 0x400) {
    if ((u8)can_redo(config) == 1) {
      sound(5);
      redo_settings(config);
      return cursor;
    }
  }
  if (PRESSED & 0x800) {
    menu_push(1);
    return cursor;
  }
  if (PRESSED & 0x20) {
    if (!(u8)can_edit()) {
      sound(6);
    } else {
      SIDE = focused_side();
      switch ((u8)row) {
      case 2:
        menu_push(1);
        return cursor;
      case 0:
        change_background();
        break;
      case 1:
        menu_push(6);
        break;
      case 5:
        POS = 0;
        menu_push(7);
        break;
      case 6:
        POS = 0;
        menu_push(8);
        break;
      case 7:
        POS = 0;
        SUB = 0;
        menu_push(9);
        break;
      case 8:
        POS = 0;
        SUB = 1;
        menu_push(9);
        break;
      case 9:
        POS = 0;
        menu_push(10);
        break;
      case 10:
        POS = 0;
        viewer_state.mode = 0;
        menu_push(11);
        break;
      case 11:
        menu_push(12);
        break;
      case 12:
      case 14:
        POS = 1;
        menu_push(8);
        break;
      case 13:
        SUB = 0;
        POS = 1;
        menu_push(9);
        break;
      case 15:
        POS = 1;
        SUB = 1;
        menu_push(9);
        break;
      case 16:
        POS = 1;
        viewer_state.mode = 3;
        menu_push(11);
        break;
      case 17:
      case 19:
        POS = 2;
        menu_push(8);
        break;
      case 18:
        SUB = 0;
        POS = 2;
        menu_push(9);
        break;
      case 20:
        POS = 2;
        SUB = 1;
        menu_push(9);
        break;
      case 21:
        POS = 2;
        viewer_state.mode = 4;
        menu_push(11);
        break;
      case 22:
        POS = 3;
        menu_push(13);
        break;
      case 23:
        POS = 6;
        menu_push(13);
        break;
      case 26:
        POS = 4;
        menu_push(13);
        break;
      case 39:
        menu_push(14);
        break;
      default:
        return cursor;
      }
      sound(19);
      remember_unit();
    }
    return cursor;
  }
  if (PRESSED & 0x80) {
    SIDE = focused_side();
    switch ((u8)row) {
    case 12:
    case 13:
    case 14:
    case 15:
    case 16:
      if (toggle_member(config, SIDE, 0, -1))
        reset(1);
      break;
    case 17:
    case 18:
    case 19:
    case 20:
    case 21:
      if (toggle_member(config, SIDE, 1, -1))
        reset(1);
      break;
    case 22:
      if (toggle_support(config, SIDE, 0, -1))
        reset(1);
      break;
    case 23:
      if (toggle_support(config, SIDE, 1, -1))
        reset(1);
      break;
    case 24:
      if (toggle_extra(config, SIDE, 1, -1))
        reset(1);
      break;
    case 25:
      if (toggle_extra(config, SIDE, 2, -1))
        reset(1);
      break;
    case 26:
      if (toggle_extra(config, SIDE, 0, -1))
        reset(1);
      break;
    }
  } else if (PRESSED & 0x10) {
    change_background();
    sound(19);
  }
  return cursor;
}
