#ifndef SRWZ_WEAPON_CHOICES_H
#define SRWZ_WEAPON_CHOICES_H

#include "map_setup.h"

typedef struct {
  s16 model, weapon, mode, other;
} LinkEntry;

extern const LinkEntry link_entries[AK_VERSION(35, 36)][5];
extern int weapon_available(FormSlot *);
extern void member_variants(Squad *, MapUnit *, Squad *, s16 *, s16 *,
                            FlagPair *);

#endif
