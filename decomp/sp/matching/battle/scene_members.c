#include "ak.h"

/* 00304E70 */
void request_member(SceneLayer *s) {
  int len, head;
  u8 *p;
  struct FileIndex *f;
  DataRef *d;
  p = s->script.op[s->script.current].args;
  f = &context->assets[0];
  d = (DataRef *)s->entries[p[2]];
  s->assets[p[2]] = source_buffer(get_store());
  head = f->offsets[*(u16 *)p];
  len = f->offsets[*(u16 *)p + 1] - head;
  request_data(f->id, head, len, d, s->assets[p[2]]);
  s->script.current++;
}

/* 00304F70 */
void await_member(SceneLayer *s) {
  u8 *p;
  DataRef *d;
  int bank;
  SceneHeader *hdr;
  int i;
  Renderer *r;
  u8 slot;
  p = s->script.op[s->script.current].args;
  d = (DataRef *)s->entries[p[2]];
  if (loading())
    return;
  reset_data(s->entries[p[2]]);
  d->offset = asset_chunk(s->assets[p[2]], 0);
  d->base = asset_chunk(s->assets[p[2]], 1);
  bank = (u8)(p[2] + 8);
  i = 1;
  hdr = (SceneHeader *)(d->base + d->offset[0]);
  r = &renderer;
  slot = p[3];
  if (hdr->flags & 2) {
    assign_slot(&r->catalog, 3, slot,
                import_resource(&r->catalog, d->base + d->offset[i], bank));
    i++;
  }

  if (hdr->flags & 4) {
    assign_slot(&r->catalog, 4, slot,
                import_resource(&r->catalog, d->base + d->offset[i], bank));
    i++;
  }

  if (hdr->flags & 8) {
    assign_slot(&r->catalog, 5, slot,
                import_resource(&r->catalog, d->base + d->offset[i], bank));
    i++;
  }

  if (hdr->flags & 16) {
    assign_slot(&r->catalog, 6, slot,
                import_resource(&r->catalog, d->base + d->offset[i], bank));
    i++;
  }

  if (hdr->flags & 0x100) {
    bind_texture(r, (u8)bank, 0, d->base + d->offset[i]);
    i++;
  }
  if (hdr->flags & 0x200) {
    bind_texture(r, (u8)bank, 1, d->base + d->offset[i]);
  }
  s->script.current++;
}
