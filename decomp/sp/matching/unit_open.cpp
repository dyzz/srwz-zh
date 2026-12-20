#include "widgets.h"
extern "C" {
extern UnitPanel *unit_panel;
extern VariantPanel *variant_panel;
extern s16 unit_slide, last_unit, last_pilot;
extern u8 variant_active;
extern int unit_delay;
extern void setup_units(UnitPanel *, u8, s8, int),
    select_unit(UnitPanel *, Unit);
extern int get_unit_number(Unit);
extern Unit viewer_pilot(Settings *, s8, s8, s8);

/* 00429DD0 */
void open_units(u8 side, s8 pos, Unit key, int partner) {
  unit_panel = new UnitPanel;
  variant_panel = new VariantPanel;
  setup_units(unit_panel, side, pos, partner);
  select_unit(unit_panel, key);
  unit_delay = 0;
  unit_slide = 6;
  variant_active = 0;
  last_unit = get_unit_number(viewer_unit((Settings *)config, side, pos));
  last_pilot = viewer_pilot((Settings *)config, side, pos, 0).id.unit;
}
}
