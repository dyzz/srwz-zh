/* Keys and tracks of the battle scripts, for wide_tracks.py: what it does for
 * every key and clock of the library. Nothing of the game is in here;
 * test_wide_tracks.py holds it against models in Python. */
#include <math.h>
#include <stdlib.h>
#include <string.h>

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef struct { /* SPRITE */
  short x, y, z, w;
  float sx, sy, rot;
  u8 color[4];
  u32 a, b;
  short u, v, du, dv, cx, cy;
  u8 m[8];
} Pic;
typedef struct { /* KEYS */
  u16 time;
  u8 commands, pad;
  u32 at;
  Pic s;
} Key;
int key_size(void) { return sizeof(Key); }

#define HIDDEN (1u << 31)
#define WIDE (1u << 23)
#define SLIDES 0xFCu
#define COLOR_SLIDES (1u << 3)
#define SHAPE_SLIDES (1u << 7)
#define MODE 0x300u
/* The fields a key can set, in stream order: mask bit, offset in Pic. The
 * first two are the scales, as shorts, and the turn, as an int. */
enum { FIELDS = 11 };
static const u16 BIT[FIELDS] = {1, 2, 4, 8, 16, 64, 128, 256, 512, 1024, 2048};
static const u8 AT[FIELDS] = {8, 16, 20, 0, 4, 40, 32, 36, 44, 48, 28};
static const Pic BLANK = {.sx = 4096, .sy = 4096, .color = {128, 128, 128, 128}, .u = 8, .v = 8, .m = {68}};

/* A sprite as the four bytes of each field. 0: a scale no key can hold. */
static int fields(const Pic *p, u32 *out) {
  short scale[2];
  int turn;
  if (!(p->sx > -32769 && p->sx < 32768 && p->sy > -32769 && p->sy < 32768 && fabsf(p->rot) < 2147483648.0f))
    return 0;
  scale[0] = p->sx, scale[1] = p->sy, turn = p->rot;
  memcpy(&out[0], scale, 4);
  memcpy(&out[1], &turn, 4);
  for (int k = 2; k < FIELDS; k++)
    memcpy(&out[k], (const u8 *)p + AT[k], 4);
  return 1;
}

/* n keys as a track's bytes. counts, sizes: of the commands of each key, whose
 * bytes are in told; or null. Returns how many bytes, or -1. */
int write_keys(const Key *keys, int n, const u8 *counts, const int *sizes, const u8 *told, u8 *out) {
  u32 first[FIELDS], last[FIELDS], now[FIELDS];
  int moving = 0;
  u8 *to = out;
  for (int i = 0; i < n; i++) {
    if (!fields(&keys[i].s, i ? now : first))
      return -1;
    for (int k = 0; i && k < FIELDS; k++)
      moving |= now[k] != first[k] ? BIT[k] : 0;
  }
  fields(&BLANK, last);
  for (int i = 0; i < n; i++) {
    u32 mask = i ? 0 : moving;
    u8 *head = to;
    fields(&keys[i].s, now);
    to += 8;
    for (int k = 0; k < FIELDS; k++) {
      if (now[k] != last[k])
        mask |= BIT[k];
      if (mask & BIT[k])
        memcpy(to, &now[k], 4), to += 4;
    }
    memcpy(last, now, sizeof last);
    memcpy(head, &keys[i].time, 2);
    head[2] = counts ? counts[i] : 0;
    head[3] = 0;
    memcpy(head + 4, &mask, 4);
    if (counts) {
      memcpy(to, told, sizes[i]);
      to += sizes[i], told += sizes[i];
    }
  }
  return to - out;
}

/* The n keys in d from start to end. 0: they are not that. */
int read_keys(const u8 *d, int start, int end, int n, Key *out) {
  Pic p = BLANK;
  int at = start, i = 0;
  for (; at < end; i++) {
    int count;
    u32 mask;
    if (i >= n || at + 8 > end)
      return 0;
    memcpy(&out[i].time, d + at, 2);
    memcpy(&mask, d + at + 4, 4);
    count = d[at + 2];
    if ((mask & ~0xFDFu) || d[at + 3] || count > 127)
      return 0;
    at += 8;
    for (int k = 0; k < FIELDS; k++) {
      if (!(mask & BIT[k]))
        continue;
      if (at + 4 > end)
        return 0;
      if (k == 0) {
        short scale[2];
        memcpy(scale, d + at, 4);
        p.sx = scale[0], p.sy = scale[1];
      } else if (k == 1) {
        int turn;
        memcpy(&turn, d + at, 4);
        p.rot = turn;
      } else
        memcpy((u8 *)&p + AT[k], d + at, 4);
      at += 4;
    }
    for (int k = 0; k < count; k++) {
      if (at + 4 > end)
        return 0;
      at += 4 + 4 * d[at + 1];
    }
    if (at > end)
      return 0;
    out[i].commands = count, out[i].pad = 0, out[i].at = at;
    out[i].s = p;
  }
  return at == end && i == n;
}

/* The keys in d without those that change nothing and fields that keep their
 * value. Returns how many bytes, *left keys; 0: they have commands; -1. */
int lean_keys(const u8 *d, int start, int end, int n, u8 *out, int *left) {
  Key *keys = malloc(n * sizeof *keys + 1);
  int size = 0, kept = 0;
  u32 now[FIELDS], last[FIELDS];
  u32 slides = 0;
  if (!read_keys(d, start, end, n, keys))
    size = -1;
  for (int i = 0; i < n && !size; i++)
    if (keys[i].commands)
      goto done;
  for (int i = 0; i < n && !size; i++) {
    u32 b = keys[i].s.b;
    if (!fields(&keys[i].s, now))
      size = -1;
    if (!i || slides || memcmp(now, last, sizeof now))
      keys[kept++] = keys[i];
    memcpy(last, now, sizeof last);
    slides = b & SLIDES;
  }
  if (!size)
    size = write_keys(keys, *left = kept, 0, 0, 0, out);
done:
  free(keys);
  return size;
}

/* See wide_tracks.keys_of. show is written over. Returns how many keys. */
int find_keys(const Pic *want, int *show, int n, const int *times, int ntimes, Key *out) {
  Pic *s = malloc(n * sizeof *s + 1);
  u8 *mark = calloc(n + 1, 1);
  int first = -1, last = 0, count = 0;
  for (int t = 0; t < n; t++) {
    if (!want[t].u || !want[t].v) /* shows nothing, and no width would read as a note */
      show[t] = 0;
    if (first < 0 && show[t] == 1)
      first = t;
  }
  if (first < 0)
    goto done;
  for (int t = 1; t < n; t++)
    if (show[t] < 0)
      show[t] = show[t - 1];
  for (int t = n - 2; t >= 0; t--)
    if (show[t] < 0)
      show[t] = show[t + 1];
  for (first = 0; show[first] != 1;)
    first++;
  for (int t = 0; t < n; t++) {
    if (show[t])
      last = t; /* the last shown stays */
    s[t] = want[last < first ? first : last]; /* so that showing the first changes one field */
    s[t].b = (s[t].b & ~SLIDES) | HIDDEN | WIDE;
    if (!show[t])
      s[t].b &= ~WIDE;
  }
  mark[0] = 1;
  for (int i = 0; i + 1 < ntimes; i++) {
    int a = times[i], b = times[i + 1], on = 1;
    if (b >= n || b <= a + 1)
      continue;
    for (int t = a; t <= b; t++)
      on &= show[t] != 0;
    for (int shape = 0; shape < 2 && on; shape++) {
      int same = 1, even = 1;
      for (int t = a; t < b && even; t++) {
        if (shape && (s[t].b & MODE) != 0x200)
          even = 0;
        for (int k = 0; k < (shape ? 4 : 5); k++) {
#define PART(t) (shape ? s[t].m[4 + k] : k < 4 ? s[t].color[k] : s[t].m[1])
          double p = PART(a), q = PART(b), r = PART(t);
          same &= r == p;
          even &= fabs(p + (q - p) * ((double)(t - a) / (b - a)) - r) <= 1.01;
        }
      }
      if (same || !even)
        continue;
      for (int t = a; t < b; t++)
        s[t].b |= shape ? SHAPE_SLIDES : COLOR_SLIDES;
      mark[a] = mark[b] = 1;
    }
  }
  for (int t = 0; t < n; t++) {
    const Pic *p = &s[t], *q = p - 1;
    if (!mark[t] && p->x == q->x && p->y == q->y && p->z == q->z && p->w == q->w && p->sx == q->sx &&
        p->sy == q->sy && p->u == q->u && p->v == q->v && p->du == q->du && p->dv == q->dv && p->cx == q->cx &&
        p->cy == q->cy && p->b == q->b &&
        ((p->b & COLOR_SLIDES) || (!memcmp(p->color, q->color, 4) && p->m[1] == q->m[1])) &&
        p->m[0] == q->m[0] && p->m[2] == q->m[2] && p->m[3] == q->m[3] &&
        ((p->b & SHAPE_SLIDES) || !memcmp(p->m + 4, q->m + 4, 4)))
      continue;
    memset(&out[count], 0, sizeof *out);
    out[count].time = t;
    out[count++].s = *p;
  }
done:
  free(s);
  free(mark);
  return count;
}
