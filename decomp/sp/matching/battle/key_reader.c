#include "ak.h"

/* 002F2FE0 */
void bind_keys(Keys *k, KeyHeader *h) {
  k->header = h;
  k->cursor = (Key *)(h + 1);
  k->commands = 0;
  k->index = 0;
  k->to = 0;
  k->from = 0;
}

/* 002F3000 */
KeyCommand *skip_keys(Keys *k) {
  KeyCommand *p = (KeyCommand *)k->cursor;
  k->cursor++;
  k->cursor += p->words;
  return p;
}

/* 002F3030 */
Key *decode_key(Keys *k, u32 *p) {
  /* This stream uses one four-byte argument for each present field.
   * The decoder does not advance for mask bit 5. */
  u32 *mask = p;
  p++;
  if (*mask & 1) {
    k->next.image.sx = ((s16 *)p)[0];
    k->next.image.sy = ((s16 *)p)[1];
    p++;
  }
  if (*mask & 2) {
    k->next.image.rot = ((int *)p)[0];
    p++;
  }
  if (*mask & 4) {
    k->next.image.color[0] = ((u8 *)p)[0];
    k->next.image.color[1] = ((u8 *)p)[1];
    k->next.image.color[2] = ((u8 *)p)[2];
    k->next.image.color[3] = ((u8 *)p)[3];
    p++;
  }
  if (*mask & 8) {
    k->next.image.x = ((s16 *)p)[0];
    k->next.image.y = ((s16 *)p)[1];
    p++;
  }
  if (*mask & 16) {
    k->next.image.z = ((s16 *)p)[0];
    k->next.image.w = ((s16 *)p)[1];
    p++;
  }
  if (*mask & 64) {
    k->next.image.cx = ((s16 *)p)[0];
    k->next.image.cy = ((s16 *)p)[1];
    p++;
  }
  if (*mask & 128) {
    k->next.image.u = ((u16 *)p)[0];
    k->next.image.v = ((u16 *)p)[1];
    p++;
  }
  if (*mask & 256) {
    k->next.image.du = ((u16 *)p)[0];
    k->next.image.dv = ((u16 *)p)[1];
    p++;
  }
  if (*mask & 512) {
    k->next.image.m[0] = ((u8 *)p)[0];
    k->next.image.m[1] = ((u8 *)p)[1];
    k->next.image.m[2] = ((u8 *)p)[2];
    k->next.image.m[3] = ((u8 *)p)[3];
    p++;
  }
  if (*mask & 1024) {
    k->next.image.m[4] = ((u8 *)p)[0];
    k->next.image.m[5] = ((u8 *)p)[1];
    k->next.image.m[6] = ((u8 *)p)[2];
    k->next.image.m[7] = ((u8 *)p)[3];
    p++;
  }
  if (*mask & 2048) {
    k->next.image.b = ((u32 *)p)[0];
    p++;
  }
  return (Key *)p;
}

/* 002F3230 */
void start_keys(Keys *k) {
  Key *src = k->cursor;
  k->to = src->time;
  k->commands = src->commands;
  k->base = k->cursor;
  sprite_init(&k->next.image);
  k->cursor = decode_key(k, (u32 *)(src + 1));
}

/* 002F3290 */
int accept_key(Keys *k, u16 time) {
  if (k->to == time) {
    k->current = k->next;
    k->from = k->to;
    return 1;
  }
  return 0;
}

/* 002F32F0 */
void advance_key(Keys *k) {
  Key *src;
  k->index++;
  if (k->index == k->header->count) {
    k->cursor = k->base;
    k->index = 0;
  }
  src = k->cursor;
  k->to = src->time;
  k->commands = src->commands;
  k->cursor = decode_key(k, (u32 *)(src + 1));
}
