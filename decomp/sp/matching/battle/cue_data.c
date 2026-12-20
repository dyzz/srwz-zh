#include "ak.h"

/* 002F2140 */
void reset_cue_data(SceneData *d) {
  d->tracks[0].count = 0;
  d->tracks[0].current = 0;
  d->tracks[1].count = 0;
  d->tracks[1].current = 0;
  d->tracks[2].count = 0;
  d->tracks[2].current = 0;
  d->tracks[3].count = 0;
  d->tracks[3].current = 0;
  reset_cue_side(&d->sides[0]);
  reset_cue_side(&d->sides[1]);
}

/* 002F2190 */
void init_cue_data(SceneData *d, Portraits *faces, CueWindow *window) {
  fill_bytes(d->header, 0, 24);
  fill_bytes(d->body, 0, 96);
#ifdef SRWZ_MAINLINE
  d->selection.enabled = context->cue_a;
  d->selection.id = context->cue_b;
  d->selection.index = context->extra;
#endif
  d->window = window;
}
