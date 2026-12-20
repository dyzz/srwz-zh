#include "menu.h"
extern int compare_memory(const void *, const void *, int);

/* 00412F20 */
void apply_config(void *ptr) {
  Settings *cfg = ptr;
  cfg->has_copy = 1;
  copy_settings(&cfg->applied, &cfg->choices);
}

/* 00412FB0 */
void restore_config(void *ptr) {
  Settings *cfg = ptr;
  if (cfg->has_copy == 1) {
    copy_settings(&cfg->choices, &cfg->applied);
    rebuild_teams(cfg);
  }
}

/* 00413050 */
void snapshot(void *ptr) {
  Settings *cfg = ptr;
  int i;
  /* The comparison excludes the last option byte. Copies retain all 158 bytes.
   */
  if (cfg->has_copy == 1 && compare_memory(&cfg->choices, &cfg->applied, 157)) {
    if (cfg->history_pos < 15) {
      copy_settings(&cfg->history[cfg->history_pos], &cfg->applied);
      cfg->history_pos++;
      cfg->history_count = cfg->history_pos;
    } else {
      for (i = 0; i < cfg->history_count - 1; i++)
        copy_settings(&cfg->history[i], &cfg->history[i + 1]);
      cfg->history_pos--;
      snapshot(cfg);
    }
  }
}

/* 00413210 */
void undo_settings(void *ptr) {
  Settings *cfg = ptr;
  int allowed = can_undo(cfg);
  if ((u8)allowed == 1) {
    cfg->had_redo = can_redo(cfg);
    cfg->direction = 1;
    copy_settings(&cfg->history[cfg->history_pos], &cfg->choices);
    cfg->history_pos--;
    copy_settings(&cfg->choices, &cfg->history[cfg->history_pos]);
    rebuild_teams(cfg);
    apply_config(cfg);
  }
}

/* 004133A0 */
void redo_settings(void *ptr) {
  Settings *cfg = ptr;
  int allowed = can_redo(cfg);
  if ((u8)allowed == 1) {
    cfg->had_undo = can_undo(cfg);
    cfg->direction = 2;
    cfg->history_pos++;
    copy_settings(&cfg->choices, &cfg->history[cfg->history_pos]);
    rebuild_teams(cfg);
    apply_config(cfg);
  }
}
