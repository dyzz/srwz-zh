#include "ak.h"

/* 002FE690 */
void init_portraits(Portraits *p) {
  p->pool = allocate_bytes(sizeof(Portrait) * 12);
  p->index = -1;
  p->current = 3;
  p->mode = 3;
  p->z = (s16)portrait_z;
  p->x = -300;
  p->y = 62;
  p->flags.all = 0;
  p->flags.b.enabled = 1;
}

/* 002FE720 */
void release_portraits(Portraits *p) {
  if (p->pool) {
    free_bytes(p->pool);
    p->pool = 0;
  }
}

/* 002FE760 */
void start_portraits(Portraits *p, int display) {
  Portrait *pool;
  int *ids;
  int *kinds;
  int count;
  if (p->count) {
    p->next = (p->current + 1) & 3;
    p->display = display;
    count = p->count;
    pool = p->pool;
    ids = p->ids;
    kinds = p->kinds;
    begin_portraits(pool, ids, kinds, count);
  }
}

/* 002FE7B0 */
int portraits_busy(Portraits *p) {
  int pending;
  if (!p->count)
    return 0;
  pending = portrait_status();
  if (!pending && p->display) {
    p->index = 0;
    p->dirty = 1;
    p->current = p->next;
  }
  return pending;
}

/* 002FE810 */
int upload_portrait(Portraits *p) {
  Portrait *data;
  PortraitSlot *slot;
  Upload palette, image;
  slot = portrait_slots;
  slot += p->current;
  data = &p->pool[p->index];
  init_upload(&palette, slot->palette, 1, 2, 0, 0, 16, 16);
  sync_transfer(0);
  send_upload(&palette, data->palette);
  finish_upload(0, 0);
  sync_transfer(0);
  init_upload(&image, slot->image, 2, 0, slot->x, slot->y, 64, 64);
  sync_transfer(0);
  send_upload(&image, data->pixels);
  finish_upload(0, 0);
  sync_transfer(0);
  p->dirty = 0;
  return 1;
}

/* 002FE910 */
u8 add_portrait(Portraits *p, u16 id, u8 kind, void *data) {
  u8 i;
  for (i = 0; i < p->count; i++) {
    if (p->ids[i] == id && p->kinds[i] == kind)
      return i;
  }
  if (i >= 12)
    return 0;
  p->ids[i] = id;
  p->kinds[i] = kind;
  p->params[i] = *(char **)data;
  p->count++;
  return i;
}
