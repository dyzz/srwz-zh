#include "ak.h"

/* 002EE9E0 */
void draw_panel(Panel *p, Transform *parent, u8 index) {
  Transform *t;
  float a;
  if (p->state <= 1)
    return;
  t = &p->pose;
  copy_transform(t, &panel_default);
  t->local.translation.v[1] += notice_offsets[index].damage_y;
  switch (p->state) {
  case 2:
    a = (float)(u32)p->time / 3.0f;
    {
      float f = 0.625f - 0.125f * a;
      t->local.scale.v[0] = f;
      t->local.scale.v[1] = f;
      t->local.scale.v[2] = 0;
      t->local.scale.v[3] = 0;
    }
    t->world.rgba.v[0] = 1;
    t->world.rgba.v[1] = 0;
    t->world.rgba.v[2] = 0;
    t->world.rgba.v[3] = a;
    break;
  case 3: {
    float f = 0.5f;
    t->local.scale.v[0] = f;
    t->local.scale.v[1] = f;
    t->local.scale.v[2] = 0;
    t->local.scale.v[3] = 0;
  }
    t->world.rgba.v[0] = 1.0f - (float)(u32)p->time / 3.0f;
    t->world.rgba.v[1] = 0;
    t->world.rgba.v[2] = 0;
    t->world.rgba.v[3] = 1;
    break;
  case 4: {
    float f = 0.5f;
    t->local.scale.v[0] = f;
    t->local.scale.v[1] = f;
    t->local.scale.v[2] = 0;
    t->local.scale.v[3] = 0;
  }
    a = (float)(u32)p->time / 10.0f;
    t->world.rgba.v[0] = a;
    t->world.rgba.v[1] = a;
    t->world.rgba.v[2] = a;
    t->world.rgba.v[3] = 1;
    break;
  case 5: {
    float f = 0.5f;
    t->local.scale.v[0] = f;
    t->local.scale.v[1] = f;
    t->local.scale.v[2] = 0;
    t->local.scale.v[3] = 0;
  } break;
  case 6:
    a = (float)(u32)p->time / 5.0f;
    {
      float f = 0.5f + 0.75f * a;
      t->local.scale.v[0] = f;
      t->local.scale.v[1] = f;
      t->local.scale.v[2] = 0;
      t->local.scale.v[3] = 0;
    }
    t->world.rgba.v[0] = 1;
    t->world.rgba.v[1] = 1;
    t->world.rgba.v[2] = 1;
    t->world.rgba.v[3] = 1.0f - a;
    break;
  }
  combine_matrix(t, parent);
  draw_node(&renderer, t, &p->icon);
}
