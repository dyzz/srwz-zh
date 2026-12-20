#include "ak.h"

/* 00304930 */
void request_scene(SceneLayer *s) {
  int len, head;
  DataRef *d;
  struct FileIndex *f;
  d = (DataRef *)s->payload[0];
  f = &context->assets[0];
  s->assets[0] = source_buffer(get_store());
  head = f->offsets[s->resource];
  len = f->offsets[s->resource + 1] - head;
  request_data(f->id, head, len, d, s->assets[0]);
  s->script.current++;
}

/* 003049F0 */
void await_scene(SceneLayer *s) {
  DataRef *d;
  int bank;
  SceneHeader *hdr;
  int i;
  Renderer *r;
  Store *store;
  if (loading())
    return;
  d = (DataRef *)s->payload[0];
  reset_data(d);
  d->offset = asset_chunk(s->assets[0], 0);
  d->base = asset_chunk(s->assets[0], 1);
  bank = (u8)(s->tags[2] + 8);
  hdr = (SceneHeader *)(d->base + d->offset[0]);
  s->attribute = hdr->attribute;
  s->allows_cutin = !!(hdr->flags & 0x40000);
  s->omit = !!(hdr->flags & 0x10000);
  s->cutin_offset = hdr->offset;
  s->extraFlag = !!(hdr->flags & 0x20000);
  store = get_store();
  if (store->bytes[1] == 0 || store->bytes[1] == 1) {
    configure_store(store, (s8)s->allows_cutin, store->bytes[1]);
    init_cutins(store);
  }
  r = &renderer;
  i = 1;

  if (hdr->flags & 1) {
    assign_slot(&r->catalog, 2, s->tags[0],
                import_resource(&r->catalog, d->base + d->offset[i], bank));
    i++;
  }

  if (hdr->flags & 2) {
    assign_slot(&r->catalog, 3, s->tags[0],
                import_resource(&r->catalog, d->base + d->offset[i], bank));
    i++;
  }

  if (hdr->flags & 4) {
    assign_slot(&r->catalog, 4, s->tags[0],
                import_resource(&r->catalog, d->base + d->offset[i], bank));
    i++;
  }

  if (hdr->flags & 8) {
    assign_slot(&r->catalog, 5, s->tags[0],
                import_resource(&r->catalog, d->base + d->offset[i], bank));
    i++;
  }

  if (hdr->flags & 16) {
    assign_slot(&r->catalog, 6, s->tags[0],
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

/* 00304D60 */
void request_triple(SceneLayer *s) {
  int index = next_random() % 3 + 2;
  Context *c = context;
  DataRef *d = (DataRef *)s->payload[0];
  int *row = c->offsets + index;
  d->b = row[0];
  request_data(c->id, d->b, row[1] - d->b, d, 0);
  s->script.current++;
}

/* 00304DE0 */
void await_triple(SceneLayer *s) {
  DataRef *d;
  if (loading())
    return;
  d = (DataRef *)s->payload[0];
  d->base = (u8 *)d->first;
  s->attribute = 0;
  s->allows_cutin = 0;
  s->omit = 0;
  s->cutin_offset = 0;
  s->extraFlag = 0;
  assign_slot(&renderer.catalog, 2, s->tags[0],
              import_resource(&renderer.catalog, d->base, 8));
  s->script.current++;
}
