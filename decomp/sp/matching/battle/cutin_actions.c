#include "ak.h"

/* 00304450 */
void request_standard(SceneLayer *s) {
  u8 *p;
  struct FileIndex *f;
  int len;
  int head;
  DataRef *d;
  p = s->script.op[s->script.current].args;
  if (!s->allows_cutin) {
    s->script.current += 2;
    s->missing = 1;
    return;
  }
  f = &context->cutins[0];
  d = (DataRef *)s->payload[1];
  if (!world_store) {
    Store *m = alloc_object(sizeof(Store));
    if (m)
      m = init_store(m);
    world_store = m;
  }
  s->standard = cutin_buffer(world_store);
  head = f->offsets[*p + s->cutin_offset];
  len = f->offsets[*p + s->cutin_offset + 1] - head;
  request_data(f->id, head, len, d, s->standard);
  playback.waiting = 1;
  s->script.current++;
}

/* 00304560 */
void await_standard(SceneLayer *s) {
  DataRef *d = (DataRef *)s->payload[1];
  int *flags;
  Renderer *r;
  int bank;
  if (loading())
    return;
  reset_data(d);
  d->offset = asset_chunk(s->standard, 0);
  d->base = asset_chunk(s->standard, 1);
  r = &renderer;
  flags = (int *)(d->base + d->offset[0]);
  bank = 14;
  assign_slot(&r->catalog, 7, s->tags[2],
              import_resource(&r->catalog, d->base + d->offset[1], (u8)bank));
  if (*flags & 0x100)
    bind_texture(r, bank, 0, d->base + d->offset[2]);
  if (*flags & 0x200)
    bind_texture(r, bank, 1, d->base + d->offset[3]);
  playback.waiting = 0;
  s->script.current++;
}

/* 003046A0 */
void request_split(SceneLayer *s) {
  int len;
  int head;
  u8 *p;
  struct FileIndex *f;
  DataRef *d;
  p = s->script.op[s->script.current].args;
  d = (DataRef *)s->payload[1];
  f = &context->cutins[1];
  if (!world_store) {
    Store *m = alloc_object(sizeof(Store));
    if (m)
      m = init_store(m);
    world_store = m;
  }
  s->split = cutin_buffer(world_store);
  head = f->offsets[*p];
  len = f->offsets[*p + 1] - head;
  request_data(f->id, head, len, d, s->split);
  playback.waiting = 1;
  s->script.current++;
}

/* 00304780 */
void await_split(SceneLayer *s) {
  DataRef *d = (DataRef *)s->payload[1];
  int *flags;
  Renderer *r;
  int bank;
  if (loading())
    return;
  reset_data(d);
  d->offset = asset_chunk(s->split, 0);
  d->base = asset_chunk(s->split, 1);
  r = &renderer;
  flags = (int *)(d->base + d->offset[0]);
  bank = 14 + s->tags[2];
  assign_slot(&r->catalog, 8, s->tags[2],
              import_resource(&r->catalog, d->base + d->offset[1], (u8)bank));
  if (*flags & 0x100)
    bind_texture(r, bank, 0, d->base + d->offset[2]);
  if (*flags & 0x200)
    bind_texture(r, bank, 1, d->base + d->offset[3]);
  playback.waiting = 0;
  s->script.current++;
}

/* 003048D0 */
void bind_split(SceneLayer *s) {
  attach_cutin(s, 8);
  s->script.current++;
}

/* 00304910 */
void wait_split(SceneLayer *s) {
  if (!s->other)
    s->script.current++;
}
