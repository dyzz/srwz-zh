#ifndef WIDE_VIEW_H
#define WIDE_VIEW_H
/* How a 16:9 pass is enlarged and moved, and the note in the scripts that says
 * so. For submit_wide.c in the game and for the offline player
 * (matching/tests/wide_play.c). */
#include "wide.h"

typedef struct {
  float zoom;  /* how much draws are enlarged, about the middle of the screen */
  float shift; /* then moved right and */
  float lift;  /* down, in GS units */
} WideView;

/* The pose itself where the view is plain, else a copy, in the first
 * argument, enlarged about the middle of the screen and moved. */
static Transform *placed(Transform *copy, Transform *pose, const WideView *view) {
  float zoom = view->zoom;
  int k;
  if (zoom == 1 && view->shift == 0 && view->lift == 0)
    return pose;
  copy_transform(copy, pose);
  for (k = 0; k < 4; k++) {
    copy->world.m.f[k][0] *= zoom;
    copy->world.m.f[k][1] *= zoom;
  }
  copy->world.m.f[3][0] += WIDE_CENTRE * (1 - zoom) + view->shift;
  copy->world.m.f[3][1] += WIDE_CENTRE * (1 - zoom) + view->lift;
  copy->local.translation.v[0] += view->shift; /* emit_tile reads this one */
  return copy;
}

/* How the shot of the moment lies: bake_wide_pieces.py lays one more track in
 * a sequence of a scene or a single close-up, a sprite that is never drawn and
 * holds the enlargement and the move (WIDE_NOTE). Without one the view is
 * plain. A mirrored scene mirrors the move. */
static void view_note(const Bin *bins, WideView *view) {
  BinCursor i;
  view->zoom = 1;
  view->shift = view->lift = 0;
  for (i = 0; i < 1024; i++) {
    const Tag *tag;
    for (tag = bins[i].head.next; tag != &bins[i].tail; tag = tag->next) {
      const DrawPacket *q = (const DrawPacket *)tag->packet;
      const Sprite *p = q->p;
      if (p->a || !WIDE_NOTE(p))
        continue;
      view->zoom = p->v / 4096.0f;
      view->shift = p->cx / 16.0f;
      if (q->t->world.m.f[0][0] < 0)
        view->shift = -view->shift;
      view->lift = p->cy / 16.0f;
      return;
    }
  }
}
#endif
