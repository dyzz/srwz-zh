#include "widgets.h"
extern "C" {
extern ModePanel *mode_panel;
extern void commit_mode(ModePanel *);

/* 00425860 */
int tick_mode(void *input) { return (s16)mode_panel->tick(input); }

/* 004258A0 */
void accept_mode(void) { commit_mode(mode_panel); }

/* 004258B0 */
void close_mode(void) {
  if (mode_panel)
    delete mode_panel;
  mode_panel = 0;
}
}
