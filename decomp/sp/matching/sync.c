#include "menu.h"
extern void sync_state(void *), update_selection(void), rebuild_teams(void *);

/* 004114D0 */
void sync_config(void *cfg) {
  sync_state(cfg);
  update_selection();
  rebuild_teams(cfg);
}
