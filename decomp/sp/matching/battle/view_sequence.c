#include "ak.h"

/* 002F2AE0 */
void open_view(LayerInfo *s) {
  if (*view_enabled == 1 && !s->active) {
    Image *p = &s->open.effect;
    image_tint(p, -500, 7);
    draw_at_depth(&renderer, &s->inverse_view, p);
  }
}

/* 002F2B50 */
void close_view(LayerInfo *s) {
  if (*view_enabled == 1 && !s->active) {
    Image *p = &s->close.effect;
    image_tint(p, 400, 8);
    draw_at_depth(&renderer, &s->inverse_view, p);
  }
}

/* 002F2BC0 */
void update_view(LayerInfo *s, u16 time, int reversed) {
  if ((u8)accept_key(&s->keys, time))
    advance_key(&s->keys);
  sprite_init(&s->keys.output.image);
  blend_key(&s->keys, time, &s->keys.output);
  if (reversed) {
    inverse_scale_transform(&s->inverse_scale, &s->keys.output.image, -1.0f);
    inverse_view_transform(&s->inverse_view, &s->keys.output.image, -1.0f);
  } else {
    inverse_scale_transform(&s->inverse_scale, &s->keys.output.image, 1.0f);
    inverse_view_transform(&s->inverse_view, &s->keys.output.image, 1.0f);
  }
  append_transform(&s->inverse_scale, s->pose);
  append_transform(&s->inverse_view, s->pose);
}

/* 002F2CB0 */
void bind_view_keys(LayerInfo *s, u8 *data) {
  bind_keys(&s->keys, (KeyHeader *)(data + data[0] * 4 + 8));
}
