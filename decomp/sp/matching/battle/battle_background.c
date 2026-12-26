#include "ak.h"

/* 002FF7E0 */
void request_background(Background *n) {
  /* The page invalidation uses a small-data bank variable. The
   * subsequent upload selects texture bank 17 directly. */
  struct FileIndex *f;
  TeamInfo *team;
  Context *c;
  int start;
  reset_data(&n->file);
  {
    int i;
    VramPage *q, *p;
    for (i = 0; i < 32; i++) {
      u32 offset = sizeof(VramPage) * i;
      p = (VramPage *)((u8 *)&renderer.images + offset);
      if (p->bank == background_bank)
        p->valid = 0;
      q = (VramPage *)((u8 *)&renderer.palettes + offset);
      if (q->bank == background_bank)
        q->valid = 0;
    }
  }
  c = context;
  f = &c->backgrounds;
  team = &c->teams[front_side];
  background_base = get_store()->table[14];
  start = f->offsets[team->background];
  request_data(f->id, start, f->offsets[team->background + 1] - start, &n->file,
               background_base);
  n->state = 4;
}

/* 002FF920 */
void load_background(Background *n) {
  DataRef *d;
  int i;
  u32 *flags;
  Renderer *r;
  if (loading())
    return;
  d = &n->file;
  reset_data(d);
  d->offset = asset_chunk(background_base, 0);
  d->base = asset_chunk(background_base, 1);
  flags = (u32 *)(d->base + d->offset[0]);
  i = 1;
  r = &renderer;
  if (*flags & 1) {
    read_maps((Maps *)n->maps, d->base + d->offset[i]);
    i++;
  }
  if (*flags & 0x100) {
    bind_texture(r, 17, 0, d->base + d->offset[i]);
    i++;
  }
  if (*flags & 0x200) {
    bind_texture(r, 17, 1, d->base + d->offset[i]);
  }
  n->state = 1;
}

/* 002FFA60 */
void background_ready(Background *n) {}

/* 002FFA70 */
void background_idle(Background *n) {}

/* 002FFA80 */
void reset_background(Background *n) {
  n->tags[1] = 0;
  n->tags[4] = 0;
  n->tags[2] = 0;
  n->tags[3] = 0;
  n->tags[0] = 0;
  n->tags[6] = 0;
  n->state = 0;
  n->type = 0;
  n->live = 0;
  init_data(&n->file);
}

/* 002FFAB0 */
Background *init_battle_background(Background *n, void *owner, Transform *t,
                            int mode) {
  Parent *parent;
  n->owner = t;
  n->type = 11;
  n->live = owner;
  parent = owner;
  copy_tags(n->tags, parent->tags);
  reset_transform(&n->transform);
  return n;
}

/* 002FFB30 */
int tick_background(Background *n) {
  switch (n->state) {
  case 3:
    request_background(n);
    break;
  case 4:
    load_background(n);
    break;
  case 1:
    background_ready(n);
    break;
  case 0:
  case 2:
    background_idle(n);
    break;
  default:
    script_error(invalid_background, background_source, AK_VERSION(325, 246));
  }
  return 0;
}
