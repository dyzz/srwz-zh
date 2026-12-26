#include "widgets.h"
extern "C" {
extern UnitPanel *unit_panel;
extern VariantPanel *variant_panel;

/* 0042A470 */
void close_units(void) {
  if (unit_panel)
    delete unit_panel;
  unit_panel = 0;
  if (variant_panel)
    delete variant_panel;
  variant_panel = 0;
}
}
