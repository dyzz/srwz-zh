#include "ak.h"

/* 002E3390 */
void request_demo(DemoFiles *d, char *seg, char *bin) {
  d->offsets = load_index(seg, 0);
  d->data = load_index(bin, 0);
  d->first = 2;
  bind_texture(&renderer, 18, 0, d->data + d->offsets[1]);
}

/* 0042A810. The four bytes feed HitInfo offsets 17, 25, 5 and 7. */
DemoHit demo_hits[7] = {{0, 0, 0, 0, {0}}, {0, 0, 1, 0, {0}}, {1, 0, 0, 0, {0}},
                        {1, 0, 1, 0, {0}}, {1, 1, 0, 0, {0}}, {2, 0, 0, 0, {0}},
                        {2, 0, 0, 1, {0}}};
