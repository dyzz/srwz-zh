#include "menu.h"
extern void close_options(void), close_load(void), close_save(void),
    stop_music(void), close_units(void), close_pilots(void),
    close_weapons(void), close_mode(void), close_actions(void);
extern void restore_config(void *), rebuild_teams(void *);
static inline void reduce_depth(void) {
  if (--DEPTH < 0)
    DEPTH = 0;
}

/* 00430DF0 */
int pop(void) {
  int more = 1;
  if (viewer_state.top <= 0)
    more = 0;
  while (more) {
    switch ((u8)menu_top()) {
    case 2:
      close_options();
      viewer_state.options = 0;
      break;
    case 3:
      close_load();
      more = 0;
      break;
    case 4:
      close_save();
      more = 0;
      break;
    case 5:
      more = 0;
      break;
    case 6:
      stop_music();
      more = 0;
      break;
    case 7:
    case 8:
      close_units();
      viewer_state.units = 0;
      reduce_depth();
      viewer_state.units_saved = 0;
      more = 0;
      break;
    case 9:
      close_pilots();
      viewer_state.pilots = 0;
      reduce_depth();
      viewer_state.pilots_saved = 0;
      SUB = 0;
      more = 0;
      break;
    case 10:
      close_weapons();
      viewer_state.weapons = 0;
      reduce_depth();
      more = 0;
      break;
    case 11:
      close_mode();
      viewer_state.mode_open = 0;
      reduce_depth();
      more = 0;
      break;
    case 13:
      if (!viewer_state.stay) {
        close_actions();
        viewer_state.actions = 0;
      } else {
        STEP = 0;
        return 1;
      }
      more = 0;
      break;
    case 14:
      break;
    }
    if (--viewer_state.top <= 0)
      more = 0;
  }
  STEP = 0;
  if (!viewer_state.top) {
    if (!viewer_state.commit)
      restore_config(config);
  } else
    switch ((u8)menu_top()) {
    case 7:
    case 8:
      if (viewer_state.units_saved == 1) {
        copy_settings(config, &UNITS);
        rebuild_teams(config);
      }
      break;
    case 9:
      if (viewer_state.pilots_saved == 1) {
        copy_settings(config, &PILOTS);
        rebuild_teams(config);
      }
      break;
    }
  return 0;
}
