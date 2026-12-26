#ifndef SRWZ_ICON_CACHE_H
#define SRWZ_ICON_CACHE_H
#include "ak.h"

typedef struct {
  s16 id, pad, frame, tail[2];
} CacheIcon;
typedef struct {
  u8 wide, tail[67];
} IconFlags;
extern s16 unit_icons[];
extern CacheIcon icon_cache[256];
extern IconFlags icon_wide[];
extern void load_unit_tile(s16), queue_unit_tile(s16);
#endif
