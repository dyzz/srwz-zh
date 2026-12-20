#include "widgets.h"
extern "C" {
extern PilotPanel *pilot_panel;
extern Unit get_pilot(PilotPanel *);
extern s8 get_source(PilotPanel *);
extern int get_sub(PilotPanel *);

/* 0041C640 */
int tick_pilots(void *input) { return (s16)pilot_panel->tick(input); }

/* 0041C680 */
Unit selected_pilot(void) { return get_pilot(pilot_panel); }

/* 0041C690 */
s8 source_position(void) { return get_source(pilot_panel); }

/* 0041C6A0 */
int source_sub(void) { return get_sub(pilot_panel); }

/* 0041C6B0 */
void close_pilots(void) {
  if (pilot_panel)
    delete pilot_panel;
  pilot_panel = 0;
}
}
