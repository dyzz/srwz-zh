#include "widgets.h"
extern "C" {
extern PilotPanel *pilot_panel;
extern s16 pilot_slide;
extern void setup_pilots(PilotPanel *, Unit, u8, s8, s8, int),
    select_pilot(PilotPanel *, Unit, Unit);
extern Unit default_pilot(Unit);

/* 0041C3D0 */
void open_pilots(Unit key, u8 side, s8 pos, Unit pilot, s8 sub, int direct) {
  pilot_panel = new PilotPanel;
  setup_pilots(pilot_panel, key, side, pos, sub, direct);
  Unit candidate = default_pilot(key);
  select_pilot(pilot_panel, pilot, candidate);
  pilot_slide = 6;
}
}
