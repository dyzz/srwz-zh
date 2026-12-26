#include "weapon_choices.h"

/* 00272970 / 00272D30 / 00279320. The caller zero-extends the index.
 * Forward an actual member pointer to the shared variant service. */
void list_variants(Squad *source, int index, Squad *target, s16 *ids,
                   s16 *size, FlagPair *bits) {
  member_variants(source, source->members[index], target, ids, size, bits);
}
