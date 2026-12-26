#include "widgets.h"
extern "C" {
extern UnitPanel *unit_panel;
extern VariantPanel *variant_panel;
extern Unit selected_unit_key;
extern s16 variant_slide;
extern u8 variant_active;
extern s8 unit_mode;
extern int unit_delay;
extern void setup_variants(VariantPanel *, s16, u8 *, Unit, s8),
    select_unit(UnitPanel *, Unit);
extern int has_variants(void *, s8);
extern void *get_variant_key(Unit);
extern Unit get_unit(UnitPanel *), get_variant(VariantPanel *);
static inline void remember_choice(const Unit &key) {
  selected_unit_key.id.unit = key.id.unit;
  selected_unit_key.id.variant = key.id.variant;
}

/* 0042A230 */
int tick_units(void *input) {
  if (!variant_active) {
    switch (unit_panel->tick(input)) {
    case 1:
      if ((u8)has_variants(get_variant_key(get_unit(unit_panel)), unit_mode) ==
          1) {
        UnitPanel *panel = unit_panel;
        u8 *entries = panel->entries;
        s16 group = panel->group;
        setup_variants(variant_panel, group, entries, get_unit(panel),
                       panel->side);
        variant_active = 1;
        variant_slide = 6;
      } else {
        remember_choice(get_unit(unit_panel));
        return 1;
      }
      break;
    case 2:
      selected_unit_key.id.unit = unit_panel->active()->pos;
      return 2;
    case -1:
      return -1;
    }
  } else {
    switch (variant_panel->tick(input)) {
    case 1: {
      remember_choice(get_variant(variant_panel));
      select_unit(unit_panel, selected_unit_key);
      unit_delay = 8;
      variant_active = 0;
      return 1;
    }
    case -1:
      variant_active = 0;
      break;
    }
  }
  return 0;
}
}
