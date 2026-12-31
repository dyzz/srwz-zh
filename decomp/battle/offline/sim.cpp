// Local SP input and output bridge. Only consume trusted, matching snapshots.
// wasm32 preserves the EE layout, including an otherwise sparse GS DMA alias.
// Movie, sound, font and portrait services are outside this visibility probe.
#include "wasm.h"
#include <chrono>
#include <ctime>
#include <thread>
#include <memory>
#include <algorithm>
#include <vector>
#include <cstring>
#include <cstdio>
#include <cmath>
#include <cfenv>
#include <cstdint>
#include <cstdlib>
#include <bit>

using u8 = uint8_t;
using u16 = uint16_t;
using i16 = int16_t;
using i32 = int32_t;
struct w2c_env {};
w2c_sp core;
w2c_env env;
u8 *mem;
template <typename T> inline T &ref(u32 a) { return *reinterpret_cast<T *>(mem + a); }
static constexpr u32 begin = 0x30519950;
static constexpr u32 cursor = 0x68c9cc;
static int mode;
struct Show {
  u32 type, p, pose, start, end;
};
std::vector<Show> draws;
inline char *str(u32 p) { return (char *)mem + p; }
void w2c_env_sincos_xy(w2c_env *, float a, u32 s, u32 c) {
  const float x = std::bit_cast<float>(0x3fc90fdb) - fabsf(a);
  float x2 = x * x, v = x;
  for (int i = 3; i >= 0; --i) {
    float q = x * ref<float>(0x4a9700 + 4 * i);
    for (int j = 3; j >= i; --j)
      q *= x2;
    v += q;
  }
  ref<float>(c) = v;
  ref<float>(s) = copysignf(sqrtf(fabsf(1.f - v * v)), a < 0 ? -1.f : 1.f);
}
float w2c_env_nearest_div(w2c_env *, float x, float y) {
  if (fabsf(y) < std::bit_cast<float>(0x00800000u))
    return std::bit_cast<float>(((std::bit_cast<u32>(x) ^ std::bit_cast<u32>(y)) & 0x80000000u) |
                                0x7f7fffffu);
  std::fesetround(FE_TONEAREST);
  volatile float value = x / y;
  std::fesetround(FE_TOWARDZERO);
  return value;
}
float w2c_env_sqrtf(w2c_env *, float x) { return sqrtf(fabsf(x)); }
float w2c_env_ease_value(w2c_env *, float x) { return sinf(x); }
u32 w2c_env_next_random(w2c_env *) {
  u64 &r = ref<u64>(ref<u32>(0x472e80) + 168);
  r = r * ref<u64>(0x4ad9a8) + 1;
  return (r >> 32) & 0x7fffffff;
}
u32 w2c_env_byte_length(w2c_env *, u32 a) { return strlen(str(a)); }
u32 w2c_env_copy_string(w2c_env *, u32 a, u32 b) {
  strcpy(str(a), str(b));
  return a;
}
u32 w2c_env_copy_n(w2c_env *, u32 a, u32 b, u32 n) {
  strncpy(str(a), str(b), n);
  return a;
}
u32 w2c_env_find_string(w2c_env *, u32 a, u32 b) {
  char *p = strchr(str(a), (char)b);
  return p ? (p - str(0)) : 0;
}
u32 w2c_env_asset_chunk(w2c_env *, u32 t, u32 i) {
  return t + ref<u32>(t + 4) + ref<u32>(t + 8 + 8 * i);
}
u32 w2c_env_texture_picture(w2c_env *, u32 t, u32 i) {
  t += mem[t + 5] ? 128 : 16;
  while (i--)
    t += ref<u32>(t);
  return t;
}
u32 w2c_env_texture_address(w2c_env *, u32 t, u32 i) { return t + ref<u16>(t + 12); }
u32 w2c_env_texture_palette(w2c_env *, u32 t) { return t + ref<u16>(t + 12) + ref<u32>(t + 8); }
void w2c_env_script_error(w2c_env *, u32 p, u32 q) {
  fprintf(stderr, "script error @%x %s %x\n", p, str(p), q);
  abort();
}
u32 heap = 0x3000000;
u32 w2c_env_alloc_object(w2c_env *, u32 n) {
  if (n > 0x20000000u - heap || (n + 15u) > 0x20000000u - heap)
    abort();
  u32 p = heap;
  heap += (n + 15) & ~15;
  memset(mem + p, 0, n);
  return p;
}
int current_frame;
// The TRI stage (not its common picture bank) is loaded separately
// from each weapon. Record the requested extent, never a fixed heap address.
u32 tri_base = 0, tri_size = 0;
bool full_run, verbose, invalidate;
int wait_channel[2], wait_io;
#ifdef SRWZ_BAKED
#include "baked_waits.hpp"
u32 w2c_env_bank_pending(w2c_env *) { return disc_timing.busy(); }
#else
u32 w2c_env_bank_pending(w2c_env *) { return 0; }
#endif
u32 w2c_env_channel_pending(w2c_env *, u32 i) { return i < 2 && wait_channel[i] > 0; }
u32 w2c_env_loading(w2c_env *) { return wait_io > 0; }
void w2c_env_clear_channel(w2c_env *, u32 i) {
  if (i < 2)
    wait_channel[i] = 0;
}
void w2c_env_draw_text_run(w2c_env *, u32, u32, u32, u32) {}
void w2c_env_end_cue(w2c_env *) {}
void w2c_env_finish_upload(w2c_env *, u32, u32) {}
void w2c_env_init_upload(w2c_env *, u32, u32, u32, u32, u32, u32, u32, u32) {}
void w2c_env_load_bank(w2c_env *, u32 slot, u32 name) {
#ifdef SRWZ_BAKED
  disc_timing.bank(slot, name);
#endif
}
void w2c_env_load_unit_tile(w2c_env *, u32) {}
void w2c_env_portrait_request(w2c_env *, u32, u32, u32, u32, u32, u32, u32 count) {
#ifdef SRWZ_BAKED
  disc_timing.face(count);
#endif
}
void w2c_env_queue_unit_tile(w2c_env *, u32) {}
void w2c_env_release_data(w2c_env *, u32) {}
#include "audit.hpp"
#include "signature.hpp"
#include "timing.hpp"
FILE *positions = nullptr;
// TRICMN sequences lie outside the weapon allocation. The relative header
// ID and this node address also appear together in the actor raster report.
bool mounted_positions = false;
FILE *layers = nullptr;
bool watch(u32 a) {
  return audit.id ? audit.selected && audit.address && a - audit.address < audit.size
                  : a >= 0x1597ac0 && a < 0x1997ac0;
}
u32 relative(u32 a) { return a - (audit.id ? audit.address : 0x1597ac0); }
void w2c_env_0x5F_dl_0x5FFPv(w2c_env *, u32) {}
u32 w2c_env_allocate_bytes(w2c_env *e, u32 size) { return w2c_env_alloc_object(e, size); }
void w2c_env_free_bytes(w2c_env *, u32) {}
u32 w2c_env_fill_bytes(w2c_env *, u32 p, u32 val, u32 n) {
  memset(mem + p, val, n);
  return p;
}
u32 w2c_env_format_path(w2c_env *, u32 p, u32 fmt, u32 va) {
  const char *s = str(ref<u32>(va));
  if (verbose)
    fprintf(stderr, "index %s %s\n", str(fmt), s);
  return snprintf(str(p), 256, "%s", s);
}
u32 load_file(const char *path, u32 dst = 0) {
  FILE *f = fopen(path, "rb");
  if (!f) {
    perror(path);
    abort();
  }
  fseek(f, 0, SEEK_END);
  auto len = ftell(f);
  rewind(f);
  if (len <= 0 || len > 0x1fffffffL)
    abort();
  if (!dst)
    dst = w2c_env_alloc_object(&env, len);
  if (dst >= 0x20000000 || u32(len) > 0x20000000u - dst || fread(mem + dst, 1, len, f) != len)
    abort();
  fclose(f);
  return dst;
}
const char *media_dir() {
  const char *dir = getenv("MEDIA");
  return dir ? dir : "media";
}
u32 w2c_env_read_index(w2c_env *, u32 p, u32) {
  const char *q = str(p);
  for (auto a = q; *a; a++)
    if (*a == '/' || *a == 92 || *a == ':')
      q = a + 1;
  char path[1024];
  int len = snprintf(path, sizeof(path), "%s/%s", media_dir(), q);
  if (len < 0 || len >= sizeof(path))
    abort();
  for (char *s = path + strlen(media_dir()) + 1; *s; s++)
    if (*s >= 97 && *s <= 122)
      *s -= 32;
  return load_file(path);
}
void w2c_env_reset_sequence_state(w2c_env *) {}
void w2c_env_stop_demo_sound(w2c_env *) {}
void w2c_env_play_demo_sound(w2c_env *, u32, u32, u32, u32, u32, u32) { abort(); }
void w2c_env_wait_sound(w2c_env *, u32) {}
void w2c_env_request_data(w2c_env *, u32 id, u32 start, u32 size, u32 data, u32 dst) {
  if (!full_run)
    return;
  char path[1024];
  snprintf(path, sizeof(path), "%s/%u-%u.dat", media_dir(), id, start);
  invalidate = true;
  u32 addr = load_file(path, dst);
#ifdef SRWZ_BAKED
  disc_timing.request(id, start, size);
#endif
  audit.request(id, start, addr);
  signature.request(id, start, size, addr);
  if (id == 25 && start) {
    tri_base = addr;
    tri_size = size;
    if (getenv("TRI_TRACE"))
      fprintf(stderr, "triple %d %u\n", current_frame, start);
  }
  if (verbose)
    fprintf(stderr, "@%d %d/%u/%u %x -> %x\n", current_frame, id, start, size, data, addr);
  if (!dst) {
    ref<u32>(data) = addr;
    ref<u32>(data + 4) = addr;
  }
}

void w2c_env_send_channel(w2c_env *, u32, u32, u32, u32) {}
void w2c_env_send_upload(w2c_env *, u32, u32) {}
void w2c_env_start_channel(w2c_env *, u32 sound, u32 i, u32) {
  if (i < 2)
    wait_channel[i] = timing.voice(current_frame, sound, i);
}
void w2c_env_stop_cues(w2c_env *) { wait_channel[0] = wait_channel[1] = 0; }
void w2c_env_sync_transfer(w2c_env *, u32) {}
static constexpr u32 spare = 0x2800800;
inline u64 ex(u32 x) { return i32(x); }
template <typename F> inline u64 pair_op(u64 a, u64 b, F op) {
  return u32(op(i32(a), i32(b))) | (u64(u32(op(i32(a >> 32), i32(b >> 32)))) << 32);
}
inline u64 pair_min(u64 a, u64 b) {
  return pair_op(a, b, [](auto x, auto y) { return std::min(x, y); });
}
inline u64 pair_max(u64 a, u64 b) {
  return pair_op(a, b, [](auto x, auto y) { return std::max(x, y); });
}
inline u64 pair_abs(u64 a) {
  return pair_op(a, 0, [](i32 x, i32 y) -> i32 { return x == INT32_MIN ? INT32_MAX : abs(x); });
}
#include "wide.inc"
#ifndef SRWZ_BAKED
u32 effect(u32 kind, u32 p = 0, u32 q = 0, u32 v = 0) {
  switch (mode) {
  case 19:
    return effect19(kind, p, q, v);
  case 20:
    return effect20(kind, p, q, v);
  case 21:
    return effect21(kind, p, q, v);
  default:
    abort();
  }
}
#endif
#include "raster.hpp"
#include "measure.hpp"
#ifdef SRWZ_BAKED
#include "gallery.hpp"
#endif
// Supplemental runs: only reuse the output of four identical alternating
// fields. Never compare pictures to decide which reference frame is closest.
void image_signature() {
  if (!signature.keys)
    return;
  auto *ctx = signature.frame_ctx;
  if (EVP_MD_CTX_copy_ex(ctx, signature.assets) != 1)
    abort();
  auto add = [&](const void *p, size_t n) {
    if (EVP_DigestUpdate(ctx, p, n) != 1)
      abort();
  };
  u32 sz = ref<u32>(cursor) - begin;
  if (sz >= 0x100000)
    abort();
  u32 fields[] = {u32(current_frame & 1), audit.id, audit.address,        u32(audit.live),
                  u32(audit.point),       sz,       u32(bindings.size()), u32(draws.size())};
  add(fields, sizeof(fields));
  add(mem + begin, sz);
  if (!bindings.empty())
    add(bindings.data(), bindings.size() * sizeof(Binding));
  if (!draws.empty())
    add(draws.data(), draws.size() * sizeof(Show));
  for (auto const &d : draws) {
    if (d.type == 10) {
      add(mem + d.p, 16);
      add(mem + d.p + 128, 64);
      add(mem + d.p + 232, 4);
      add(mem + d.p + 400, 52);
      add(mem + d.p + 480, 24);
    } else if (d.type == 0 && note.is_node(d.p - 400)) {
      add(mem + d.p - 400, 12);
      add(mem + d.p + 60, 4);
      add(mem + d.p + 80, 4);
    }
  }
  for (const auto &[k, v] : note.prex) {
    add(&k, 4);
    add(&v, 4);
  }
  for (int j = 0; j < 2; j++)
    for (int i = 0; i < 4; i++) {
      u32 q = 0x685cb0 + j * 5312 + i * 1296;
      add(mem + q + 128, 4);
      add(mem + q + 176, 8);
      add(mem + q + 752, 8);
    }
  unsigned char hash[EVP_MAX_MD_SIZE];
  unsigned n;
  if (EVP_DigestFinal_ex(ctx, hash, &n) != 1 || n != 32 ||
      fwrite(hash, 1, 32, signature.keys) != 32)
    abort();
}
void signature_frame() {
  if (!signature.ctx || !audit.selected)
    return;
  u32 sz = ref<u32>(cursor) - begin;
  if (sz >= 0x100000)
    abort();
  u32 header[] = {0x706c6179, u32(current_frame),   u32(audit.live),  u32(audit.point),
                  sz,         u32(bindings.size()), u32(draws.size())};
  signature.put(header, sizeof(header));
  signature.put(mem + begin, sz);
  if (!bindings.empty())
    signature.put(bindings.data(), bindings.size() * sizeof(Binding));
  for (auto const &d : draws) {
    signature.put(&d, sizeof(d));
    if (d.type == 10) {
      signature.put(mem + d.p + 128, 64);
      signature.put(mem + d.p + 400, 52);
      signature.put(mem + d.p + 480, 24);
    }
  }
}
void w2c_env_hook(w2c_env *, u32 k, u32 n) {
  if (!k) {
    audit.part(n);
#ifdef SRWZ_BAKED
    gallery.part(n);
#endif
    const u32 seq = ref<u32>(n + 264);
    if (layers && watch(seq))
      fprintf(layers, "%d,%u,%u,%u,%u,%u,%u\n", current_frame, relative(seq), ref<u16>(n + 268),
              mem[n + 256], mem[n + 258], mem[n + 280], mem[n + 283]);
  }
  if (k == 2 && (analyze || signature.keys) && (mem[ref<u32>(n + 480) + 1] & ~3) == 128)
    note.prex[n] = ref<float>(n + 176);
#ifndef SRWZ_BAKED
  if (mode < 16)
    return;
  if (!k) {
    hudcode(3);
    return;
  }
  const auto type = mem[ref<u32>(n + 480) + 1];
  if (k == 1 && (type < 128 || type > 133)) {
    hudcode(2, n);
    if (mode >= 19)
      effect(2, n);
  }
  if (k == 2 && ((type & ~3) == 128) && !(mem[n + 430] & 64))
    hudcode(1, n);
#endif
}
#ifndef SRWZ_BAKED
u32 w2c_env_project_row(w2c_env *, u32 m, u32 v, u32 dx, u32 dy, u32 start, u32 scroll, u32 z,
                        u32 rotated) {
  if (mode < 19 || z != 0x7e0c)
    return scroll;
  ref<u16>(spare + 512) = 0;
  ref<u16>(spare + 624) = start;
  ref<u64>(spare + 784) = ref<u64>(dy);
  ref<u64>(spare + 800) = ref<u64>(dx);
  ref<u32>(spare + 832) = ref<u32>(v);
  ref<u32>(spare + 864) = ref<u32>(v + 32);
  auto result = effect(3, 0, m, scroll);
  ref<u32>(v) = ref<u32>(spare + 832);
  ref<u32>(v + 32) = ref<u32>(spare + 864);
  return result;
}
void w2c_env_project_column(w2c_env *, u32 v, u32 z) {
  if (mode < 20 || z != 0x7e0c)
    return;
  ref<u32>(spare + 832) = ref<u32>(v);
  ref<u32>(spare + 864) = ref<u32>(v + 32);
  effect(4, 0, 0, 0);
  ref<u32>(v) = ref<u32>(spare + 832);
  ref<u32>(v + 32) = ref<u32>(spare + 864);
}
#endif
void hud() {
  const auto end = ref<u32>(cursor);
  if (end == begin || mode == 0)
    return;
  if (end < begin || end - begin >= 0x100000) {
    fprintf(stderr, "packet overflow %x\n", end);
    abort();
  }
  u32 chain = spare + 1024;
  memset(mem + spare, 0, 64);
  ref<u64>(spare + 8) = end;
  ref<u32>(spare + 20) = 128;
  ref<u32>(chain) = 0x30000000 | ((end - begin) >> 4);
  ref<u32>(chain + 4) = begin & 0x1ffffff;
  ref<u32>(0x8c8cc4) = 0;
  hudcode(0, chain, chain + 16);
}

#ifdef SRWZ_BAKED
#include "baked_shadow.hpp"
#include "baked_ground.hpp"
// A command node can already belong to the following camera when Note
// walks the draw list. Only retry ambiguous fields with this trace enabled.
// Count references during submission, before the camera can recycle nodes.
struct MountLifetime {
  FILE *log = nullptr;
  std::set<u32> used;
  bool incomplete = false;

  bool open() {
    if (auto path = getenv("MOUNT_LIFETIME")) {
      log = fopen(path, "w");
      if (!audit.id || !log)
        return false;
      fprintf(log, "mount lifetime 1\n");
    }
    return true;
  }

  void submitted(u32 p) {
    if (!log)
      return;
    u32 node = p - 400;
    int depth = 0;
    while (note.is_node(node)) {
      if (++depth > 48) {
        incomplete = true;
        return;
      }
      used.insert(node);
      node = ref<u32>(node + 4);
    }
  }

  void finish() {
    if (!log)
      return;
    for (const Show &s : draws) {
      if (s.type != 10 || !note.is_node(s.p))
        continue;
      u32 now = ref<u32>(s.p + 480);
      if (s.pose == now || now >= 0x1fffffffU || s.pose >= 0x1fffffffU)
        continue;
      int count = 0;
      for (const Show &item : draws)
        if (item.type == 10 && item.p == s.p)
          ++count;
      fprintf(log, "%d,%u,%u,%d,%u,%d,%d,%d,%d\n", current_frame, s.p,
              relative(s.pose), int(mem[s.pose + 1]), relative(now), int(mem[now + 1]),
              count, int(used.contains(s.p)), int(incomplete));
    }
    used.clear();
    incomplete = false;
  }

  bool close() {
    if (!log)
      return true;
    bool ok = !ferror(log);
    return fclose(log) == 0 && ok;
  }
} lifetime;


#endif

void w2c_env_see(w2c_env *, u32 t, u32 p, u32 pose, u32 b, u32 e) {
#ifdef SRWZ_BAKED
  if (t == 0) {
    if (note.capturing)
      note.submit(p);
    lifetime.submitted(p);
    ground.submit(p);
    gallery.texture(p, b, e);
  }
#endif
#ifndef SRWZ_BAKED
  if (t == 0 && mode >= 19) {
    effect(1, p);
    e = ref<u32>(cursor);
  }
#endif
  draws.push_back({t, p, pose, b, e});
}
void w2c_env_child(w2c_env *, u32 n, u32 pass) {
  u32 h = ref<u32>(n + 480);
  if ((mem[h + 1] & ~3) == 128) {
    if (note.capturing && note.is_node(n) && mem[h + 1] <= 129)
      note.actor(n);
    draws.push_back({10, n, h, 0, 0});
    if (positions && (watch(h) || (mounted_positions && audit.id && audit.selected)))
      fprintf(positions, "%d,%u,%u,%u,%u,%u,%u,%u,%u,%u,%d,%d\n", current_frame, relative(h), n,
              mem[h + 1], ref<u16>(n + 492), ref<u16>(n + 494), mem[n + 430], ref<u32>(n + 176),
              ref<u32>(n + 180), ref<u32>(n + 128), ref<i16>(n + 400), ref<i16>(n + 402));
  }
}
void output() {
  bool first = true;
  auto hex = [](u32 p, u32 n) {
    putchar('"');
    for (; n--; p++)
      printf("%02x", mem[p]);
    putchar('"');
  };
  putchar('[');
  for (auto d : draws) {
    if (!first)
      putchar(',');
    first = false;
    printf("[%u,%u,%u,", d.type, d.p, d.pose);
    hex(d.p, d.type == 10 ? 512 : d.type == 1 ? 40 : 64);
    if (d.type != 10) {
      putchar(',');
      hex(d.pose, 192);
      putchar(',');
      hex(d.start, d.end - d.start);
    }
    putchar(']');
  }
  puts("]");
}
// Limit CPU occupancy instead of skipping simulation ticks or changing the
// precision of the scan. No scheduling time enters the battle clock.
class DutyCycle {
  using Clock = std::chrono::steady_clock;
  std::clock_t cpu = std::clock();
  Clock::time_point wall = Clock::now();
  double fraction = 1.;
public:
  DutyCycle() {
    if (const char *p = getenv("SIM_CPU_FRACTION")) {
      fraction = strtod(p, nullptr);
      if (!(fraction > 0 && fraction <= 1.0)) {
        fprintf(stderr, "SIM_CPU_FRACTION must be in (0,1]\n");
        exit(2);
      }
    }
  }
  void tick() {
    if (fraction == 1.) return;
    auto now = std::clock();
    if (now == std::clock_t(-1) || now - cpu < CLOCKS_PER_SEC/24) return;
    auto elapsed = std::chrono::duration<double>(double(now-cpu)/CLOCKS_PER_SEC/fraction);
    std::this_thread::sleep_until(wall + elapsed);
    cpu = std::clock();
    wall = Clock::now();
  }
};

int main(int argc, char **argv) {
  wasm_rt_init();
  wasm2c_sp_instantiate(&core, &env);
  mem = w2c_sp_memory(&core)->data;
  std::fesetround(FE_TOWARDZERO);
  if (argc < 3 ||
      (argc > 4 && *argv[4] == 'a' && (argc < 7 || atoi(argv[6]) < 1 || atoi(argv[6]) >= 1263))) {
    fprintf(stderr, "usage: sim INIT.mem MAX_TICKS [0|4|19|20|21] a BATTLE.ctx TWP_ID "
                    "[PREPARED.out] or sim STATE.mem TICKS MODE r FIRST PARITY\n");
    return 2;
  }
  auto *f = fopen(argv[1], "rb");
  if (!f || fread(mem, 1, 0x2000000, f) != 0x2000000)
    return 1;
  fclose(f);
  if (const char *s = getenv("RNG"))
    ref<u64>(ref<u32>(0x472e80) + 168) = strtoull(s, nullptr, 0);
#ifdef SRWZ_BAKED
  mode = argc > 3 ? atoi(argv[3]) : 23;
  if (mode != 0 && mode != 23)
    return 2;
  ref<u32>(0x81da50) = mode != 0;
#else
  mode = argc > 3 ? atoi(argv[3]) : 4;
  if (mode != 0 && mode != 4 && mode != 19 && mode != 20 && mode != 21)
    return 2;
  if (!mode)
    ref<u32>(0x81da50) = 0;
#endif
  for (int i = 0; i < 2; i++)
    wait_channel[i] = (mem[0x62061e + i] || mem[0x46cc9e + i] == i) ? 120 : 0;
  wait_io = ref<u32>(0x4ed160) ? (ref<u32>(0x4ed158) + 6) / 13 : 0;
  full_run = argc > 4 && (*argv[4] == 'p' || *argv[4] == 'a');
  if (!full_run && ref<u32>(0x4ed160) && ref<u32>(0x4ed108) == 0x688d20) {
    auto team = ref<u32>(0x75e738);
    auto bg = ref<u32>(0x5a2c30 + 80 + 1628 * team + 1612);
    auto offset = ref<u32>(ref<u32>(0x5a2c30 + 48) + 4 * bg);
    char path[1024];
    snprintf(path, sizeof(path), "%s/20-%u.dat", media_dir(), offset);
    load_file(path, ref<u32>(0x75e840));
  }
  verbose = !!getenv("TRACE");
  if (getenv("POSITIONS") && !(positions = fopen(getenv("POSITIONS"), "w")))
    return 9;
  if (getenv("LAYERS") && !(layers = fopen(getenv("LAYERS"), "w")))
    return 10;
  signature.start();
  timing.start();
  if (full_run) {
    wait_io = 0;
    wait_channel[0] = wait_channel[1] = 0;
    ref<u32>(0x81da54) = 4;
    if (argc > 5) {
      FILE *ctx = fopen(argv[5], "rb");
      if (!ctx || fread(mem + 0x5a2c30, 1, 4296, ctx) != 4296 || fgetc(ctx) != EOF)
        return 3;
      fclose(ctx);
    }
    if (*argv[4] == 'a')
      audit.start(atoi(argv[6]));
    w2c_sp_start_offline(&core);
#ifdef SRWZ_BAKED
    disc_timing.active = getenv("BAKED_LOAD_DELAYS") != nullptr;
    if (disc_timing.active)
      fprintf(stderr, "offline estimated loads v5\n");
    if (const char *s = getenv("BAKED_NEAR_LAG")) {
      if (!disc_timing.active || (strcmp(s, "-3") && strcmp(s, "-1") && strcmp(s, "1")))
        return 18;
      disc_timing.near_lag = atoi(s);
      fprintf(stderr, "offline near lag %d\n", disc_timing.near_lag);
    }
#endif
    if (argc > 7) {
      u8 ctx[4296];
      auto g = fopen(argv[7], "rb");
      if (!g || fread(ctx, 1, sizeof(ctx), g) != sizeof(ctx) || memcmp(ctx, mem + 0x5a2c30, 4296)) {
        fprintf(stderr, "context differs\n");
        return 3;
      }
      fclose(g);
    }
    if (verbose) {
      auto file = fopen("start.ctx", "wb");
      fwrite(mem + 0x5a2c30, 1, 4296, file);
      fclose(file);
    }
  }
  mounted_positions = getenv("MOUNTED_POSITIONS");
  if (mounted_positions) {
    if (!audit.id || !positions)
      return 9;
    fprintf(stderr, "offline mounted positions 1\n");
  }
  if (getenv("MEASURE")) {
    bands_only = !!getenv("BANDS_ONLY");
    include_bands = bands_only || !!getenv("BANDS");
    if (include_bands)
      bands = fopen((std::string(getenv("MEASURE")) + ".bands").c_str(), "w");
    if (include_bands && !bands)
      return 13;
    analyze = true;
    edge_only = !getenv("FORCE_FULL");
    attribution = !getenv("APPROX");
    results = fopen((std::string(getenv("MEASURE")) + ".frames").c_str(), "w");
    bodies = fopen((std::string(getenv("MEASURE")) + ".actors").c_str(), "w");
    if (!results || !bodies)
      return 4;
  }
  bool actor_only = !!getenv("ACTORS_ONLY");
  int start_expected = getenv("FIRST") ? atoi(getenv("FIRST")) : 0;
  int capture = getenv("SNAP") ? atoi(getenv("SNAP")) : 0;
  std::set<int> marks;
  if (getenv("MARKS")) {
    FILE *f = fopen(getenv("MARKS"), "r");
    if (!f)
      return 11;
    int t;
    while (fscanf(f, "%d", &t) == 1)
      marks.insert(t);
    fclose(f);
    if (marks.empty())
      return 12;
  }
  // A diagnostic view for selected full frames only. Re-render each
  // contributing field before deinterlacing. Never mask the final RGB image.
  std::unique_ptr<Display> omitted;
  FILE *counterfactual = nullptr;
  unsigned omit_tag = 0;
  int omit_slot = -1;
  if (const char *filter = getenv("WITHOUT_ACTOR")) {
    if (marks.empty() || !analyze || bands_only || actor_only || edge_only ||
        sscanf(filter, "%u,%d", &omit_tag, &omit_slot) != 2)
      return 14;
    counterfactual = fopen((std::string(getenv("MEASURE")) + ".without").c_str(), "wb");
    if (!counterfactual)
      return 15;
    omitted = std::make_unique<Display>();
  }
  const int parity = getenv("PARITY") ? atoi(getenv("PARITY")) : 0;
#ifdef SRWZ_BAKED
  // The release gallery needs the composed image at a handful of clocks.
  // Skip provenance and detection in this pass but feed the same four
  // fields to the deinterlacer. A missed request is an error.
  const bool stills = getenv("BAKED_STILLS") != nullptr;
  size_t saved = 0;
  if (stills && (!audit.id || analyze || marks.empty()))
    return 17;
  const bool owners = getenv("MOUNT_OWNERS") != nullptr;
  whole_owner = getenv("WHOLE_OWNER") != nullptr;
  if (whole_owner && (!owners || !getenv("MOUNT_REQUESTS")))
    return 23;
  if (owners) {
    if (!audit.id || !analyze || !actor_only || bands_only || edge_only || !attribution || marks.empty())
      return 22;
    fprintf(stderr, "offline submitted owners 1\n");
    if (whole_owner)
      fprintf(stderr, "offline whole owner 1\n");
  }
  if (const char *path = getenv("MOUNT_REQUESTS")) {
    if (!owners)
      return 23;
    FILE *input = fopen(path, "r");
    if (!input)
      return 23;
    int f;
    u32 n;
    while (fscanf(input, "%d %u", &f, &n) == 2) {
      if (!marks.contains(f) || !note.is_node(n))
        return 23;
      note.requests[f].insert(n);
    }
    if (!feof(input) || note.requests.size() != marks.size())
      return 23;
    fclose(input);
    note.restrict_nodes = true;
    fprintf(stderr, "offline actor bounds 1\n");
  }
  if (!shadows.open(stills || analyze || !marks.empty() || !audit.id) || !ground.open(stills) || !lifetime.open())
    return 20;
  gallery.start();
#endif
  DutyCycle budget;
  for (int i = 1; i <= atoi(argv[2]); i++) {
    if (!(i&3)) budget.tick();
    current_frame = i;
    if (full_run && ref<u32>(0x4ee928) == 1)
      ref<u32>(0x4ee928) = 2;
    draws.clear();
    bindings.clear();
    note.prex.clear();
    audit.before();
#ifdef SRWZ_BAKED
    note.capturing = (owners && marks.contains(i)) || shadows.start(i);
    if (ground.partner != ~0u) {
      auto next = marks.lower_bound(i);
      note.capturing = next != marks.end() && *next <= i + 3;
    }
    if (note.capturing)
      note.start();
    ground.before();
    gallery.before();
#endif
    auto stop = w2c_sp_run_frame(&core);
    audit.after();
#ifdef SRWZ_BAKED
    if (note.capturing)
      note.finish();
    lifetime.finish();
#endif
    timing.track(i, audit.selected, audit.live, audit.point);
    hud();
    signature_frame();
    for (int &left : wait_channel)
      if (left > 0)
        --left;
    if (wait_io > 0)
      --wait_io;
    if (invalidate) {
      atlas.clear();
      invalidate = false;
    }
    if (audit.id) {
#ifdef SRWZ_BAKED
      gallery.observe(parity);
#endif
      bool prime = start_expected && i < start_expected && i + 3 >= start_expected;
      if (signature.keys && (prime || audit.selected))
        image_signature();
      auto nearest = marks.lower_bound(i);
#ifdef SRWZ_BAKED
      if (note.shadow_audit && note.capturing) {
        field_shift = (parity + i) & 1;
        shadows.measure();
      }
      if (stills && nearest != marks.end() && *nearest <= i + 3) {
        field_shift = (parity + i) & 1;
        surface.draw();
        display.push(field_shift, surface.color, *nearest == i);
        if (ground.pair)
          ground.second(field_shift, *nearest == i);
        if (*nearest == i) {
          if (!audit.selected || fwrite(display.out, sizeof(display.out), 1, stdout) != 1)
            return 18;
          if (ground.pair && fwrite(ground.pair->out, sizeof(ground.pair->out), 1, stdout) != 1)
            return 18;
          ++saved;
        }
      }
#endif
      if (analyze && (audit.selected || prime) && (!capture || i + 3 >= capture) &&
          (marks.empty() || (nearest != marks.end() && *nearest <= i + (actor_only ? 0 : 3)))) {
        field_shift = (parity + i) & 1;
        if (bands_only)
          analyze = false;
        // region() skips the colour pass when the requested actor does
        // not touch a margin. A whole-owner comparison needs both images
        // even for a centre-only actor or a completely empty field.
        if (note.restrict_nodes && !whole_owner) {
          note.bounds = true;
          surface.draw();
          note.bounds = false;
          if (note.region())
            surface.draw();
        } else
          surface.draw();
        if (bands_only)
          analyze = true;
        if (!actor_only)
          display.push(field_shift, surface.color, true);
        if (omitted) {
          for (const auto &s : note.shapes) {
            if (!s.root) continue;
            const auto &v = note.bodies[s.root];
            if (v.id == omit_tag && v.slot == omit_slot) hidden.insert(s.source);
          }
          if (!hidden.empty()) {
            analyze = false;
            excluded.draw();
            analyze = true;
            omitted->push(field_shift, excluded.color, true);
            hidden.clear();
          } else {
            omitted->push(field_shift, surface.color, true);
          }
        }
        if (audit.selected && !capture && (marks.empty() || i == *nearest)) {
          report_observation();
          if (omitted && fwrite(omitted->out, sizeof(omitted->out), 1, counterfactual) != 1)
            return 16;
          if (!marks.empty() && !edge_only && !actor_only)
            fwrite(display.out, sizeof(display.out), 1, stdout);
        }
        if (capture == i) {
          auto f = fopen((std::string(getenv("MEASURE")) + ".bin").c_str(), "wb");
          fwrite(display.out, sizeof(display.out), 1, f);
          fclose(f);
          report_observation();
          break;
        }
      }
      if (stop) {
        audit.ended = stop;
        break;
      }
    } else if (full_run) {
      u32 D = 0x6892f0;
      if (i < 120 || i % 100 == 0)
        printf("%d %u %u:%u %u:%u %u %x %u %zu\n", i, ref<u32>(0x75e6fc), mem[0x685870 + 1026],
               mem[0x685870 + 224 + mem[0x685870 + 1026] * 8], mem[D + 826],
               mem[D + 24 + mem[D + 826] * 8], ref<u16>(D + 1870), ref<u32>(D + 916),
               w2c_sp_scene_time(&core, 0), draws.size());
    } else if (argc > 4 && *argv[4] == 'r') {
      int first = argc > 5 ? atoi(argv[5]) : 1;
      if (i + 3 < first)
        continue;
      field_shift = ((argc > 6 ? atoi(argv[6]) : 0) + i) & 1;
      surface.draw();
      display.push(field_shift, surface.color, i >= first);
      if (i >= first) {
        if (analyze)
          report_observation();
        if (!edge_only)
          fwrite(display.out, sizeof(display.out), 1, stdout);
      }
    } else
      output();
    if (stop) {
      fprintf(stderr, "end %i @%i\n", stop, i);
      break;
    }
  }
#ifdef SRWZ_BAKED
  gallery.close();
  if (!shadows.close() || !ground.close() || !lifetime.close())
    return 21;
  if (stills && saved != marks.size())
    return 19;
#endif
  if (audit.id)
    audit.finish();
  signature.close();
  if (counterfactual)
    fclose(counterfactual);
  if (positions)
    fclose(positions);
  if (layers)
    fclose(layers);
  wasm2c_sp_free(&core);
  wasm_rt_free();
}
