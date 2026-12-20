#include "ak.h"

/* 002F5500 */
void draw_node(Renderer *r, Transform *t, void *node) {
  Sprite *p = (Sprite *)node;
  NodeDepth index;
  DrawPacket *q;
  if (((IconBits *)&p->b)[3].bit5)
    index = (NodeDepth)(512.0f + ((Vector *)&t->world.m)[3].v[2]) + p->z;
  else
    index = (NodeDepth)(512.0f + ((Vector *)&t->world.m)[3].v[2]);
#ifndef SRWZ_MAINLINE
  /* The EE converts the composed depth to unsigned before adding the
   * optional sprite bias. An underflow also selects the final bin. */
  if (index >= 1024)
    index = 1023;
#endif
  q = (DrawPacket *)reserve_tags(&r->bins[index], 1)->packet;
  q->t = t;
  q->p = p;
}

/* 002F5630 */
void draw_at_depth(Renderer *r, Transform *t, void *node) {
  Sprite *p = (Sprite *)node;
  s16 index = p->z + 512;
  DrawPacket *q;
  q = (DrawPacket *)reserve_tags(&r->bins[index], 1)->packet;
  q->t = t;
  q->p = p;
}

/* 002F56A0 */
void upload_pixels(Renderer *r, VramPage *page, TextureEntry *e) {
  Picture *p = e->info;
  if (p->format == 4)
    r->output = upload_block(r->output, page->address, p->width / 2 / 64, 0,
                             e->pixels, p->width / 2 * p->height / 16, 0, 0,
                             p->width / 2, p->height / 2);
  else
    r->output = upload_block(r->output, page->address, p->width / 2 / 64, 0,
                             e->pixels, p->width * p->height / 16, 0, 0,
                             p->width / 2, p->height / 2);
}

/* 002F57B0 */
void upload_colors(Renderer *r, VramPage *page, u8 **pal) {
  r->output =
      upload_block(r->output, page->address, 1, 0, *pal, 64, 0, 0, 16, 16);
}
