#include "ak.h"

/* 003041B0 */
void request_extra(SceneLayer *s) {
  Turn *t = &turns[turn_index];
  Shot *shot = AT_INDEX(Shot, t->shots, s->tags[2]);
  HitInfo *info = shot->hits.targets[shot->hits.skip].info;
  s8 index = extra_index(info);
  int len, head;
  struct FileIndex *f;
  DataRef *d;
  if (use_attribute(info))
    index += (s8)s->attribute;
  d = (DataRef *)s->payload[2];
  f = &context->assets[1];
  s->extra_data = page_buffer(get_store());
  head = f->offsets[index];
  len = f->offsets[index + 1] - head;
  request_data(f->id, head, len, d, s->extra_data);
  playback.waiting = 1;
  s->script.current++;
}

/* 00304300 */
void await_extra(SceneLayer *s) {
  DataRef *d;
  Renderer *r;
  int bank;
  Turn *t;
  if (loading())
    return;
  d = (DataRef *)s->payload[2];
  reset_data(d);
  d->offset = asset_chunk(s->extra_data, 0);
  d->base = asset_chunk(s->extra_data, 1);
  t = &turns[turn_index];
  bank = (u8)(s->tags[2] + 12);
  r = &renderer;
  if (t->kind == 1)
    assign_slot(&r->catalog, 10, s->tags[0],
                import_resource(&r->catalog, d->base + d->offset[1], bank));
  else
    assign_bank(&r->catalog, 10,
                import_resource(&r->catalog, d->base + d->offset[1], bank));
  bind_texture(r, (u8)bank, 1, d->base + d->offset[2]);
  playback.waiting = 0;
  s->script.current++;
}
