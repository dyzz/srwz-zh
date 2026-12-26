#include "ak.h"

/* 00302B70 */
void load_actor(Actor *a) {
  int bank;
  DataRef *d;
  int i;
  ActorHeader *h;
  Renderer *r;
  float sign;
  Pose *p;
  {
    int side, slot;
    side = a->tags[3];
    slot = a->tags[0];
    bank = (u8)((side << 2) + slot);
  }
  if (loading())
    return;
  d = (DataRef *)a->payload;
  reset_data(d);
  d->offset = asset_chunk(a->asset, 0);
  d->base = asset_chunk(a->asset, 1);
  h = (ActorHeader *)(d->base + d->offset[0]);
  if (h->flags & 0x10000)
    a->special = 1;
  else
    a->special = 0;
  r = &renderer;
  i = 1;
  if (h->flags & 1) {
    assign_slot(&r->catalog, a->tags[3], a->tags[0],
                import_resource(&r->catalog, d->base + d->offset[i], bank));
    i++;
  }
  if (h->flags & 0x100) {
    bind_texture(r, (u8)bank, 0, d->base + d->offset[i]);
    i++;
  }
  if (h->flags & 0x200)
    bind_texture(r, (u8)bank, 1, d->base + d->offset[i]);
  a->distance = h->offset * 8;
  sign = a->tags[3] ? -1.0f : 1.0f;
  p = &a->active.local;
  copy_transform(&a->active, &overlay_default);
  p->translation.v[0] = a->distance;
  p->translation.v[1] += offheight;
  p->translation.v[2] += offdepth;
  {
    p->scale.v[0] = p->scale.v[0] * offscale;
    p->scale.v[1] = p->scale.v[1] * offscale;
  }
  p->translation.v[0] *= sign;
  p->scale.v[0] *= sign;
  copy_transform(&a->defaults, &a->active);
  a->shadow_w = h->width * 2;
  a->shadow_h = h->height * 2;
  if (a->link_now) {
    Part *p;
    Shadow *sh;
    a->anim = free_part(&renderer);
    p = a->anim;
    {
      u8 slot = a->tags[0];
      p->cursor.bank = a->tags[3];
      p->cursor.actor = slot;
    }
    p->cursor.groupId = 1;
    p = a->anim;
    p->tag_override = 0;
    p->delay = 0;
    a->anim->loops = -1;
    bind_part(a->anim, a, &a->transform, 0);
    a->shadow = free_shadow(&renderer);
    {
      u16 height, width = h->width * 2;
      height = h->height * 2;
      sh = a->shadow;
      sh->w = width;
      sh->h = height;
    }
    a->shadow->z = -32;
    init_shadow(a->shadow, (Parent *)a, &a->transform, 0);
  }
  a->variant = h->kind;
  a->state = 4;
}
