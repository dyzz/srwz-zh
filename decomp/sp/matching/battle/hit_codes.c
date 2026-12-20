#include "ak.h"

/* 002ECB10 */
u16 extra_index(HitInfo *hit) { return extra_codes[hit->state].id; }

/* 002ECB30 */
int extra_icon(HitInfo *hit) { return extra_codes[hit->state].icon; }

/* 002ECB50 */
int has_extra(HitInfo *hit) { return hit->extra != 0; }

/* 002ECB60 */
int use_attribute(HitInfo *hit) { return extra_codes[hit->state].uses != 0; }
