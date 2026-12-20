#include "ak.h"

/* 002E9FA0 */
void init_actor_label(Icon *ic) {
  Sprite *p = &ic->image;
  p->z = 22;
  p->u = 360;
  p->v = 40;
  p->du = 0;
  p->dv = 56;
  p->w = 0;
  p->cx = -312;
  p->cy = -224;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 57;
  p->m[3] = 1;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((IconBits *)&p->b)[3].bit5 = 1;
  ic->depth = 16;
}

/* 002EA030 */
void setup_actor_info(InfoBox *b, int index) {
  b->icon.image.du = actor_uv[index][0];
  b->icon.image.dv = actor_uv[index][1];
}

/* 002EA060 */
void init_actor_info(InfoBox *b) {
  init_actor_label(&b->icon);
  b->widget.state = 0;
  b->widget.time = 0;
  b->widget.ticks[1] = 10;
  b->widget.ticks[2] = 40;
  b->widget.ticks[3] = 10;
}

/* 002EA0B0 */
void draw_actor_info(InfoBox *b, Transform *parent) {
  Widget *w = &b->widget;
  if (w->state) {
    switch (w->state) {
    case 1:
      b->icon.image.cx =
          -312.0f - (b->icon.image.u + 8) *
                        (1.0f - (float)w->time / (float)w->ticks[w->state]);
      break;
    case 2:
      b->icon.image.cx = -312;
      break;
    case 3:
      b->icon.image.cx = -312.0f - (b->icon.image.u + 8) * (float)w->time /
                                       (float)w->ticks[w->state];
      break;
    }
    draw_node(&renderer, parent, &b->icon);
  }
}

/* 002EA280 */
void init_screen_label(Icon *ic) {
  Sprite *p = &ic->image;
  p->z = 22;
  p->u = 176;
  p->v = 40;
  p->du = 0;
  p->dv = 176;
  p->w = 0;
  p->cx = -312;
  p->cy = -224;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 57;
  p->m[3] = 1;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((IconBits *)&p->b)[3].bit5 = 1;
  ic->depth = 16;
}

/* 002EA310 */
void setup_screen_info(InfoBox *b, int index) {
  b->icon.image.du = screen_uv[index][0];
  b->icon.image.dv = screen_uv[index][1];
}

/* 002EA340 */
void init_screen_info(InfoBox *b) {
  init_screen_label(&b->icon);
  b->widget.state = 0;
  b->widget.time = 0;
  b->widget.ticks[1] = 10;
  b->widget.ticks[2] = 40;
  b->widget.ticks[3] = 10;
}

/* 002EA390 */
void draw_screen_info(InfoBox *b, Transform *parent) {
  Widget *w = &b->widget;
  if (w->state) {
    switch (w->state) {
    case 1:
      b->icon.image.cx =
          -312.0f - (b->icon.image.u + 8) *
                        (1.0f - (float)w->time / (float)w->ticks[w->state]);
      break;
    case 2:
      b->icon.image.cx = -312;
      break;
    case 3:
      b->icon.image.cx = -312.0f - (b->icon.image.u + 8) * (float)w->time /
                                       (float)w->ticks[w->state];
      break;
    }
    draw_node(&renderer, parent, &b->icon);
  }
}

/* 002EA560 */
void init_details_label(Icon *ic) {
  Sprite *p = &ic->image;
  p->z = 22;
  p->u = 152;
  p->v = 40;
  p->du = 360;
  p->dv = 56;
  p->w = 0;
  p->cx = 160;
  p->cy = -224;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 57;
  p->m[3] = 1;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((IconBits *)&p->b)[3].bit5 = 1;
  ic->depth = 16;
}

/* 002EA600 */
void configure_info(InfoBox *b, int index) {
  b->icon.image.du = details_uv[index][0];
  b->icon.image.dv = details_uv[index][1];
}

/* 002EA630 */
void init_details(InfoBox *b) {
  init_details_label(&b->icon);
  b->widget.state = 0;
  b->widget.time = 0;
  b->widget.ticks[1] = 10;
  b->widget.ticks[2] = 40;
  b->widget.ticks[3] = 10;
}

/* 002EA680 */
void draw_details(InfoBox *b, Transform *parent) {
  Widget *w = &b->widget;
  if (w->state) {
    switch (w->state) {
    case 1:
      b->icon.image.cx =
          160.0f + (b->icon.image.u + 8) *
                       (1.0f - (float)w->time / (float)w->ticks[w->state]);
      break;
    case 2:
      b->icon.image.cx = 160;
      break;
    case 3:
      b->icon.image.cx = 160.0f + (b->icon.image.u + 8) * (float)w->time /
                                      (float)w->ticks[w->state];
      break;
    }
    draw_node(&renderer, parent, &b->icon);
  }
}

/* 002EA850 */
void init_alt_label(Icon *ic) {
  Sprite *p = &ic->image;
  p->z = 22;
  p->u = 512;
  p->v = 40;
  p->du = 0;
  p->dv = 0;
  p->w = 0;
  p->cx = -296;
  p->cy = -208;
  p->m[0] = 68;
  p->m[1] = 0;
  p->m[2] = 0;
  p->m[3] = 0;
  p->m[4] = 0;
  p->m[5] = 0;
  p->m[6] = 0;
  p->m[7] = 0;
  p->a = 0;
  p->b = 0;
  ((IconBits *)&p->b)[3].bit5 = 1;
  ((IconBits *)&p->b)[1].bit5 = 1;
  ic->depth = 18;
}

/* 002EA8F0 */
void init_alt_info(AltInfo *b, u8 row) {
  b->row = row * 40;
  init_alt_label(&b->icon);
}

/* 002EA910 */
void draw_alt_info(AltInfo *b, Transform *parent) {
  b->icon.image.dv = b->row;
  draw_node(&renderer, parent, &b->icon);
}
