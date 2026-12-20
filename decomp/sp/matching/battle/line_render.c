#include "ak.h"

/* 002F1F40 */
int render_cues(SceneData *d, int render, int hidden, int layer) {
  int i;
  for (i = 0; i < 2; i++) {
    Cue *c = AT_INDEX(Cue, cues, i);
    if (c->id == layer) {
      int busy = channel_pending(i);
      switch (c->state) {
      case 0:
        break;
      case 1:
        if (busy)
          c->state++;
        break;
      case 2:
        if (!busy)
          c->state++;
        break;
      case 3:
        if (busy)
          c->state--;
        else
          advance_line(d, i);
        break;
      default:
        script_error(bad_channel, service_source, AK_VERSION(1938, 2301));
        break;
      }
    }
  }
  /* The two voice channels advance even when drawing is suppressed. */
  if (!*hide_dialogue && !hidden)
    draw_dialogue(d);
  return render;
}

/* 002F20B0 */
void draw_dialogue(SceneData *d) {
  if (d->resource >= 0) {
    CueWindow *w;
    portraits.index = d->resource;
    portraits.dirty = 1;
    portraits.current = portraits.next;
    w = d->window;
    w->row = 0;
    w->column = 0;
    cue_text(d->window, d->header, -1, -1, 0);
    next_row(d->window);
    cue_text(d->window, d->body, -1, -1, 0);
  }
}
