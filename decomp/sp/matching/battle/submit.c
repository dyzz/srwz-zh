#include "ak.h"

/* 002FD040 */
void submit_bins(Renderer *r) {
  BinCursor i;
  for (i = 0; i < 1024; i++) {
    Tag *tag = r->bins[i].head.next;
    while (tag != &r->bins[i].tail) {
      DrawPacket *q = (DrawPacket *)tag->packet;
      Sprite *p = q->p;
      if (!((IconBits *)&p->b)[3].high) {
        switch (p->a) {
        case 0:
          emit_sprite(r, p, q->t);
          break;
        case 1:
          emit_mesh(r, (MapSprite *)p, q->t);
          break;
        case 2:
          emit_tile(r, p, q->t);
          break;
        case 3:
          emit_portrait(r, p, q->t);
          break;
        }
      }
      tag = tag->next;
    }
  }
}

/* 002FD160 */
void set_clip(Renderer *r, int left, int right, int top, int bottom) {
  /* The four 16-bit fields are inclusive limits. The GIF packet sends
   * SCISSOR_1 and PABE in AD format. */
  u64 rect = (u64)(u32)left | ((u64)(u32)right << 16) | ((u64)(u32)top << 32) |
             ((u64)(u32)bottom << 48);
  r->output->value = 0x1000000000008002ULL;
  r->output->reg = 14;
  r->output++;
  r->output->value = rect;
  r->output->reg = 64;
  r->output++;
  r->output->value = 0;
  r->output->reg = 73;
  r->output++;
}
