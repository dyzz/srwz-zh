#include "ak.h"

/* Keep the two address calculations for the same image data independent. */
#if defined(__MWERKS__) && !defined(SP_DEFAULT_PROPAGATION)
#pragma opt_propagation off
#endif

/* 002F22F0 */
void init_view(LayerInfo *s, int index, u8 side) {
  s->side = side;
  {
    Image *p = &s->open.effect;
    int data = (int)&s->storage;
    image_init(p, data);
  }
  {
    Image *p = &s->close.effect;
    int data = (int)((u8 *)s + 1600);
    image_init(p, data);
  }
  s->active = 0;
  s->index = index;
  s->mode = 17;
}

#if defined(__MWERKS__) && !defined(SP_DEFAULT_PROPAGATION)
#pragma opt_propagation reset
#endif

/* 002F2350 */
float scene_shift(LayerInfo *s) { return scene_windows[s->reset].shift; }

/* 002F2370 */
float scene_scale(LayerInfo *s) { return scene_windows[s->reset].scale; }

/* 002F2390 */
float scene_depth(LayerInfo *s) { return scene_windows[s->reset].depth; }
