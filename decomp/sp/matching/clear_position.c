#include "menu.h"

/* MWCC normally folds the signed leader index into a constant address.
 * Here the original zero-extends that index and scales it by
 * sizeof(MemberChoice). This file-local setting reproduces that code
 * generation. It is not evidence that the original project used this pragma. */
#if defined(__MWERKS__) && !defined(SP_DEFAULT_PROPAGATION)
#pragma opt_propagation off
#endif

/* 00411790 */
void clear_position(void *cfg, s8 side, int pos) {
  SideCopy *p = side_choices(cfg, side);
  clear_choice(&p->members[(u8)pos]);
  /* A TRI attack requires both wingmen. Removing either resets the leader's
   * weapon. */
  if ((u8)pos == 1 || (u8)pos == 2) {
    if (attack_flags(p->members[0].key.id.unit, p->slot) & 4) {
      s8 leader = 0;
      p->slot = default_slot(p->members[(u8)leader].key,
                             p->members[(u8)leader].pilots.units[0], leader);
    }
  }
  rebuild_teams(cfg);
}
