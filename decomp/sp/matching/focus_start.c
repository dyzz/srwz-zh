#include "menu.h"
typedef struct {
  Focus *target;
  int info[2];
} Location;
extern Focus *focused_item;
extern Location *find_focused(Focus *), *first_focus(void);
extern void set_focus(Focus *);

/* 00416ED0 */
void prepare_settings(void) {
  if (!find_focused(focused_item)) {
    Location *p = first_focus();
    if (p)
      set_focus(p->target);
  }
}
