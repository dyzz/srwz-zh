#include "ak.h"

/* 002E8F90 */
void bind_demo_texture(Files *d) {
  bind_texture(&renderer, 18, 0, d->data + d->offsets[1]);
}

/* 002E8FC0 */
void request_demo(Files *d, struct FileIndex *index) {
  int *a = &index->offsets[context->cue_b * 2];
  d->start = a[0];
  d->next = a[1];
  request_data(index->id, d->start, a[2] - d->start, d, 0);
}
