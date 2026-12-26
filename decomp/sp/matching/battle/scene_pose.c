#include "ak.h"

/* 002F26E0 */
void compose_scene(LayerInfo *s, Transform *parent, int rev) {
  Turn *t = &turns[turn_index];
  copy_transform(s->view, &overlay_default);
  s->view->local.translation.v[1] += scene_shift(s);
  /* Fork before combining with the parent. Scene scale never
   * changes the original view matrix. */
  copy_transform(s->pose, s->view);
  combine_matrix(s->view, parent);
  s->pose->local.scale.v[0] *= scene_scale(s);
  s->pose->local.scale.v[1] *= scene_scale(s);
  combine_matrix(s->pose, parent);
  copy_transform(s->transform, s->view);
  ((Vector *)&s->transform->world.m)[0].v[0] *= t->side ? -1.0f : 1.0f;
  ((Vector *)&s->transform->world.m)[3].v[2] = scene_depth(s);
  s->transform->local.translation.v[2] = scene_depth(s);
  copy_transform(&s->oriented, s->pose);
  ((Vector *)&s->oriented.world.m)[0].v[0] *= t->side ? -1.0f : 1.0f;
  if (*view_enabled == 1 && !s->active) {
    float sign = rev ? -1.0f : 1.0f;
    Sprite *p = &s->keys.output.image;
    sprite_init(p);
    if (t->side) {
      inverse_scale_transform(&s->inverse_scale, p, -1.0f);
      inverse_view_transform(&s->inverse_view, p, -1.0f);
      append_transform(&s->inverse_scale, s->pose);
      append_transform(&s->inverse_view, s->pose);
      measure_view(s, 0.5f * sign, sign, -1.0f);
    } else {
      inverse_scale_transform(&s->inverse_scale, p, 1.0f);
      inverse_view_transform(&s->inverse_view, p, 1.0f);
      append_transform(&s->inverse_scale, s->pose);
      append_transform(&s->inverse_view, s->pose);
      measure_view(s, 0.5f * sign, sign, 1.0f);
    }
  }
}
