#ifndef WIDE_RULES_H
#define WIDE_RULES_H
/* What the offline rules (wide_rules.c) know of a 16:9 frame besides
 * wide_view.h. */
#include "../wide_view.h"

typedef struct {
  WideView at;
  float half;     /* scene half-width of the output, WIDE_HALF169 or more */
  int layer;      /* AIM_STRETCH, 1 + a picture of focus_keys to move, or 0 */
  const Bin *bin; /* the bin being drawn, to find neighbours; may be null */
} WideShot;

/* GS X of the 4:3 and the output window edges, the latter before the shift and
 * the zoom. */
#define WIDE_INNER_LEFT (WIDE_CENTRE - WIDE_XSCALE * WIDE_HALF43)
#define WIDE_INNER_RIGHT (WIDE_CENTRE + WIDE_XSCALE * WIDE_HALF43)
#define WIDE_OUTER_LEFT(s)                                                     \
  (WIDE_CENTRE - (WIDE_XSCALE * (s)->half + (s)->at.shift) / (s)->at.zoom)
#define WIDE_OUTER_RIGHT(s)                                                    \
  (WIDE_CENTRE + (WIDE_XSCALE * (s)->half - (s)->at.shift) / (s)->at.zoom)
/* The zoom at which 4:3's width fills the output. It shows 168 of 4:3's 224
 * rows, 135 of them above the dialogue band. The first is WIDE_TOP unless
 * shots.txt says otherwise, and WIDE_TOP_MOST at most: many shots end at row
 * 182. */
#define WIDE_ZOOM (WIDE_HALF169 / WIDE_HALF43)
#define WIDE_TOP 14.0f
#define WIDE_TOP_MOST 46.0f
#define WIDE_CLEAR 135.0f

/* How a shot is enlarged. */
typedef struct {
  int figure; /* 1 + the index in figure_keys of a picture it shows, or 0 */
  int focus;  /* the same in focus_keys */
  float top;  /* the first row of 4:3's 224 to show */
  float zoom; /* 1: not enlarged, but see layer */
  int layer;  /* as in WideShot */
  float row;  /* about which it is enlarged */
} Aim;
#define AIM_STRETCH -1 /* the pictures that span 4:3 get 16:9's width */
#define FIGURE_FADES_IN 1  /* it appears in the middle of a shot */
#define FIGURE_FADES_OUT 2 /* and goes in the middle of one */
#endif
