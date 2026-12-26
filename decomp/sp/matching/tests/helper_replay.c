/* Host adapter. Use offsets into local objects, never dereference EE pointers.
 * Only the application services reached by the eight helpers are stubbed. */
#include "animation/animation_files.c"
#include "animation/cache_unit_icon.c"
#include "animation/hit_feedback.c"
#include "animation/materialize_pool.c"
#include "animation/portrait_loader.c"
#include "animation/unit_icon.c"
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

_Static_assert(sizeof(Portrait) == 0x4200 && sizeof(Tile) == 24 &&
                   sizeof(CacheIcon) == 10 && sizeof(IconFlags) == 68,
               "input sizes");

static Tag tags[1280];
static u8 payload[1280 * 512];

int replay_pool(u32 header, u32 first, u32 storage, int n, int stride,
                u32 *out) {
  FreePool pool = {0};
  if (n < 2 || n > 1280 || stride < 1 || stride > 512)
    return 0;
  memset(tags, 0, sizeof(tags));
  materialize_pool((Bin *)&pool, tags, n, stride, payload);
  if (pool.tags != tags || pool.free != (u32)n || pool.head.prev ||
      pool.tail.next || pool.head.next != tags ||
      pool.tail.prev != tags + n - 1)
    return 0;
  for (int i = 0; i < n; ++i) {
    if (tags[i].prev != (i ? tags + i - 1 : &pool.head) ||
        tags[i].next != (i + 1 < n ? tags + i + 1 : &pool.tail) ||
        tags[i].packet != payload + i * stride)
      return 0;
    out[3 * i] = storage + (u32)((u8 *)tags[i].packet - payload);
    out[3 * i + 1] = i ? first + 12 * (i - 1) : header;
    out[3 * i + 2] = i + 1 < n ? first + 12 * (i + 1) : header + 12;
  }
  return n;
}

_Alignas(16) s16 unit_icons[65536] = {0};
_Alignas(16) IconFlags icon_wide[65536] = {0};
CacheIcon icon_cache[256];
static int mode, key;
void load_unit_tile(s16 id) {
  mode = 1;
  key = id;
}
void queue_unit_tile(s16 id) {
  mode = 2;
  key = id;
}
int replay_icon(int id, int mapped, int option, const u8 *entries) {
  if (id < 0 || id > 65535)
    return -1;
  unit_icons[id] = mapped;
  memcpy(icon_cache, entries, sizeof(icon_cache));
  mode = 0;
  cache_unit_icon(id, option);
  return mode && key != (s16)mapped ? -1 : mode;
}

int replay_tile(int id, int mapped, int wide, const u8 *entries, u8 *state) {
  if (id < 0 || id > 65535)
    return -1;
  unit_icons[id] = mapped;
  icon_wide[id].wide = wide;
  memcpy(icon_cache, entries, sizeof(icon_cache));
  Tile tile;
  memcpy(&tile, state, sizeof(tile));
  int r = get_tile(id, &tile);
  memcpy(state, &tile, sizeof(tile));
  return r;
}

s16 hit_enabled, hit_on_a, hit_off_a, hit_on_b, hit_off_b;
s16 hit_duration[1], hit_a[1], hit_b[1], hit_c[1], hit_d[1];
u8 notice_flag_a[1], notice_flag_b[1], notice_flag_c[1], notice_flag_d[1];
void replay_hit(int a, int b, int c, int d, int e, int f, u8 *out) {
  notify_hit(a, b, c, d, e, f);
  const u8 levels[] = {*notice_flag_a, *notice_flag_b, *notice_flag_c,
                       *notice_flag_d};
  const s16 times[] = {*hit_duration, *hit_a,   *hit_b,    *hit_c,   *hit_d,
                       hit_enabled,   hit_on_a, hit_off_a, hit_on_b, hit_off_b};
  memcpy(out, levels, sizeof(levels));
  memcpy(out + sizeof(levels), times, sizeof(times));
}

const char host_format[] = "host:%s";
static char path[256];
int format_path(char *buf, const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  int n = vsnprintf(buf, 256, fmt, ap);
  va_end(ap);
  return n;
}
int resolve_file(char *buf) {
  strcpy(path, buf);
  return 7;
}
void *read_index(char *buf, int flag) {
  strcpy(path, buf);
  return path + flag;
}

int replay_path(char *name, int flag, char *out) {
  if (strlen(name) > 250 || flag < -1 || flag > 1)
    return -1;
  if (flag < 0) {
    if (animation_file_id(name) != 7)
      return -1;
  } else if (load_index(name, flag) != path + flag)
    return -1;
  strcpy(out, path);
  return (int)strlen(out);
}

int *portrait_ids, *portrait_kinds, portrait_reads, portrait_copies,
    portrait_phase, portrait_working, *portrait_input, portrait_buf0[4],
    portrait_buf1[4], decode_src, decode_flag;
Portrait *portrait_output, *decode_dst;

static int ids[12], kinds[12], source[2], pending, request, kind, remaining,
    released;
static Portrait images[12];

void portrait_request(int id, int face, int a, int b, Portrait *out, int index,
                      int count) {
  request = id;
  kind = face;
  remaining = count;
  portrait_output = out;
  portrait_input = source;
}

int loading(void) { return pending; }
void release_data(void *p) {
  released = p == portrait_buf0 ? 0 : p == portrait_buf1 ? 1 : -2;
}

/* The external file service supplies the input pointer on a request. Use a
 * 32-bit token for it. Only capture the selected output as a slot number. */
static void result(int *out) {
  int values[] = {portrait_phase,
                  portrait_reads,
                  portrait_copies,
                  portrait_working,
                  (int)(portrait_ids - ids),
                  (int)(portrait_kinds - kinds),
                  (int)(portrait_output - images),
                  request,
                  kind,
                  remaining,
                  released,
                  decode_flag,
                  decode_src,
                  decode_dst ? (int)(decode_dst - images) : -1};
  memcpy(out, values, sizeof(values));
}

int replay_begin(const int *src, const int *style, int n, int *out) {
  if (n < 1 || n > 12)
    return -1;
  memcpy(ids, src, n * sizeof(int));
  memcpy(kinds, style, n * sizeof(int));
  released = -1;
  decode_flag = decode_src = 0;
  decode_dst = 0;
  begin_portraits(images, ids, kinds, n);
  result(out);
  return 1;
}

int replay_advance(int busy, int decoder, int token, int *out) {
  if (!portrait_working)
    return -1;
  request = kind = remaining = released = -1;
  pending = busy;
  decode_flag = decoder;
  source[1] = token;
  int rc = portrait_status();
  result(out);
  return rc;
}
