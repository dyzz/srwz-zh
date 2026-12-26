#include "ak.h"

/* 002F23B0 */
void measure_view(LayerInfo *s, float scale, float rev, float face) {
  Transform t;
  Vector v[4];
  const Vector *base;
  facing_transform(&t, &s->keys.output.image, face);
  combine_matrix(&t, 0);
  switch (s->reset) {
  case 0:
    base = single_corners;
    break;
  case 1:
    base = paired_corners;
    break;
  default:
    base = split_corners;
    break;
  }
  {
    int i;
    Vector *d = v;
    for (i = 0; i < 4; i++) {
      d[i].q = base[i].q;
    }
  }
  project_vector(&v[0], &t.world.m, &v[0]);
  project_vector(&v[1], &t.world.m, &v[1]);
  project_vector(&v[2], &t.world.m, &v[2]);
  project_vector(&v[3], &t.world.m, &v[3]);
  {
    float lo = v[0].v[0] < v[1].v[0] ? v[0].v[0] : v[1].v[0];
    float hi = v[2].v[0] < v[3].v[0] ? v[2].v[0] : v[3].v[0];
    s->left = lo < hi ? lo : hi;
  }
  {
    float lo = v[0].v[0] > v[1].v[0] ? v[0].v[0] : v[1].v[0];
    float hi = v[2].v[0] > v[3].v[0] ? v[2].v[0] : v[3].v[0];
    s->right = lo > hi ? lo : hi;
  }
  {
    float lo = v[0].v[1] < v[1].v[1] ? v[0].v[1] : v[1].v[1];
    float hi = v[2].v[1] < v[3].v[1] ? v[2].v[1] : v[3].v[1];
    s->top = lo < hi ? lo : hi;
  }
  {
    float lo = v[0].v[1] > v[1].v[1] ? v[0].v[1] : v[1].v[1];
    float hi = v[2].v[1] > v[3].v[1] ? v[2].v[1] : v[3].v[1];
    s->bottom = lo > hi ? lo : hi;
  }

  if (playback.skip)
    s->speed = 2;
  else
    s->speed = 1;
  s->tick = (u8)!playback.lock;
  s->facing = face;
  s->reverse = rev;
  s->xscale = scale;
  s->yscale = scale;
}
