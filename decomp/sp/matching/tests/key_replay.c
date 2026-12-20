/* Walk complete key streams with the matched parser on a host. All offsets
 * are block-relative. The input is validated before any C decoding. */
#include "ak.h"
#include "image.c"
#include "key_reader.c"
#include "sequence.c"
#include <string.h>

_Static_assert(sizeof(Sprite) == 52 && sizeof(Key) == 4 &&
                   sizeof(KeyCommand) == 4 && sizeof(KeyHeader) == 4,
               "SP key sizes");

static u32 word(const u8 *p) {
  u32 n;
  memcpy(&n, p, 4);
  return n;
}

static int validate_track(const u8 *data, u32 length, const u8 *track) {
  u32 a = word(track), start = word(track + 4), end = word(track + 8);
  if ((a | start | end) & 3 || a >= start || start >= end || end > length ||
      start - a > 12)
    return 0;
  int count = word(data + a) >> 16;
  if (!count)
    return 0;
  for (int k = 0; k < count; k++) {
    if (end - start < 8)
      return 0;
    u32 mask = word(data + start + 4);
    int commands = data[start + 2];
    /* This is the stream reader. It walks the signed count directly and
     * never copies commands into the fixed array used by the dispatcher. */
    if (commands > 127 || (mask & ~0xfdfu))
      return 0;
    u32 step = 8 + 4 * __builtin_popcount(mask);
    if (step > end - start)
      return 0;
    start += step;
    for (int j = 0; j < commands; j++) {
      if (end - start < 4)
        return 0;
      step = 4 + 4 * data[start + 1];
      if (step > end - start)
        return 0;
      start += step;
    }
  }
  return start == end ? count : 0;
}

int replay_tracks(const u8 *data, u32 len, const u8 *tracks, u32 count, u8 *out,
                  u32 capacity) {
  u32 used = 0;
  for (u32 i = 0; i < count; i++) {
    const u8 *row = tracks + 12 * i;
    int n = validate_track(data, len, row);
    if (!n || n > (capacity - used) / 60)
      return -1;
    Keys k = {0};
    bind_keys(&k, (KeyHeader *)(data + word(row)));
    k.cursor = (Key *)(data + word(row + 4));
    start_keys(&k);
    for (int j = 0; j < n; j++) {
      if (j != k.index || !accept_key(&k, k.to))
        return -2;
      memcpy(out + used, &k.to, 2);
      out[used + 2] = k.commands;
      out[used + 3] = 0;
      for (int c = 0; c < k.commands; c++)
        skip_keys(&k);
      u32 pos = (const u8 *)k.cursor - data;
      memcpy(out + used + 4, &pos, 4);
      memcpy(out + used + 8, &k.current.image, sizeof(Sprite));
      used += 60;
      advance_key(&k);
    }
    if (k.index || k.to != k.base->time)
      return -3;
  }
  return used;
}

/* Exercise each nonempty group independently. Synthetic time increments
 * and cursor rewinds belong to separate tests. */
int replay_items(const u8 *b, u32 len, u8 *out, u32 capacity) {
  if (len < 8 || (b[3] & 1))
    return -1;
  u32 end = 4 + 4 * b[1];
  u32 at = end + 4 + 2 * b[3];
  u32 origin = at + 4 * (b[2] + 1);
  if (origin > len || b[4] != 0 || b[end] > b[3] || capacity != 8u * b[end])
    return -2;
  Resource r = {0};
  r.groups = (Group *)(b + 4);
  r.items = (Item *)(b + end + 4);
  r.offsets = (u32 *)(b + at);
  r.base = (u32 *)(b + origin);
  Cursor c = {0};
  c.res = &r;
  u32 used = 0;
  for (int i = 0; i < b[1]; i++) {
    u32 first = r.groups[i].offset, next = r.groups[i + 1].offset;
    if (first > next || next > b[end])
      return -3;
    c.groupId = i;
    for (int j = first; j < next; j++) {
      u32 id = r.items[j].id;
      if (id >= b[2] || r.offsets[id] >= (len - origin) / 4)
        return -4;
      if (j == first)
        reset_seq(&c);
      else {
        c.item++;
        bind_seq(&c);
      }
      out[used] = c.groupId;
      out[used + 1] = c.item;
      out[used + 2] = c.seqId;
      out[used + 3] = c.left;
      u32 offset = (const u8 *)c.seq - b;
      memcpy(out + used + 4, &offset, 4);
      used += 8;
    }
  }
  return used;
}
