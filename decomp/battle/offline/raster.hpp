#include <array>
#include <utility>
using std::clamp;
using std::max;
using std::min;
using std::vector;
constexpr int W = 640, H = 224;
int field_shift = 0;
struct Pixel {
  u8 r, g, b, a;
};
struct V {
  float x, y, u, v;
  u32 z;
  int color[4];
};
struct Binding {
  u32 at, info, px, clut;
};
vector<Binding> bindings;
#ifdef SRWZ_BAKED
// Preserve the lookup addresses separately. The existing frame digest
// covers the resolved binding and must not depend on tracing being enabled.
static u32 last_entry, last_palette;
#endif
void w2c_env_track_tile(w2c_env *, u32 tag, u32 e, u32 pal) {
#ifdef SRWZ_BAKED
  last_entry = e;
  last_palette = pal;
#endif
  bindings.push_back({tag, ref<u32>(e), ref<u32>(e + 4), ref<u32>(pal)});
}
static bool analyze = false, edge_only = false;
#ifdef SRWZ_BAKED
// For contact sheets only. Keep the exact GS sample locations on a
// 320 x 112 grid. Measurements and full stills always use the full grid.
static bool thumbnails = false;
#endif
static std::set<u32> hidden;
static bool attribution = false, bands_only = false, include_bands = false;
constexpr int actor_step = 4;
struct Atlas {
  std::map<std::tuple<u32, u32, int, int, int, int>, vector<Pixel>> images;
  size_t bytes = 0;
  void clear() {
    images.clear();
    bytes = 0;
  }
};
static Atlas atlas;
struct Texture {
  int w, h, format, base, filter, op, alpha;
  int minx, maxx, miny, maxy, sx, sy;
  u32 px, clut;
  void init(Binding b, const u64 *regs) {
    w = ref<u16>(b.info + 20);
    h = ref<u16>(b.info + 22);
    px = b.px;
    clut = b.clut;
    format = mem[b.info + 19];
    base = (regs[22] >> 56 & 15) << 4;
    filter = (regs[20] & 0x60) != 0;
    op = regs[6] >> 35 & 3;
    alpha = regs[6] >> 34 & 1;
    u64 c = regs[8];
    sx = c & 3;
    sy = c >> 2 & 3;
    minx = c >> 4 & 1023;
    maxx = c >> 14 & 1023;
    miny = c >> 24 & 1023;
    maxy = c >> 34 & 1023;
  }
  static __attribute__((always_inline)) inline int coord(int n, int a, int b, int mode, int size) {
    switch (mode) {
    case 1:
      return clamp(n, 0, size - 1);
    case 2:
      return min(max(n, a), b) & (size - 1);
    case 3:
      return ((n & a) | b) & (size - 1);
    default:
      return n & (size - 1);
    }
  }
  const Pixel *page = nullptr;
  void decode() {
    auto &v = atlas.images[std::make_tuple(px, clut, w, h, format, base)];
    if (v.empty()) {
      if (w < 1 || h < 1 || w > 1024 || h > 1024 || (format != 4 && format != 5))
        abort();
      v.resize(size_t(w) * h);
      for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++)
          v[y * w + x] = lookup(x, y);
      atlas.bytes += v.size() * 4;
    }
    page = v.data();
  }
  __attribute__((always_inline)) inline Pixel at(int x, int y) const {
    x = coord(x, minx, maxx, sx, w);
    y = coord(y, miny, maxy, sy, h);
    return page[y * w + x];
  }
  __attribute__((always_inline)) inline Pixel lookup(int x, int y) const {
    int index;
    const int shift = (((y + 2) >> 2) & 1) * 4;
    const int yy = (((y & ~3) >> 1) + (y & 1)) & 7;
    const int col = yy * w * 2 + ((x + shift) & 7) * 4;
    if (format == 4) {
      int addr = (y >> 7) * (w << 6) + (x >> 7) * 256 + ((x & 96) >> 1) * w + (y & 112) * 2 + col +
                 ((x >> 3) & 3);
      index = ((mem[px + addr] >> ((y & 2) * 2)) & 15) + base;
    } else {
      int addr = (y & ~15) * w + (x & ~15) * 2 + col + ((y >> 1) & 1) + ((x >> 2) & 2);
      index = mem[px + addr];
    }
    index = (index & 231) | ((index & 8) << 1) | ((index & 16) >> 1);
    return ref<Pixel>(clut + 4 * index);
  }
  __attribute__((always_inline)) inline Pixel sample(float u, float v) const {
    if (!filter)
      return at(int(floorf(u)), int(floorf(v)));
    int fu = int(floorf(u * 16)) - 8, fv = int(floorf(v * 16)) - 8;
    int x = fu >> 4, y = fv >> 4, t = fu & 15, s = fv & 15;
    using Bytes = uint8_t __attribute__((ext_vector_type(4)));
    using Wide = uint16_t __attribute__((ext_vector_type(4)));
    auto load = [](Pixel val) __attribute__((always_inline)) {
      return __builtin_convertvector(std::bit_cast<Bytes>(val), Wide);
    };
    int x0 = coord(x, minx, maxx, sx, w), x1 = coord(x + 1, minx, maxx, sx, w);
    int y0 = coord(y, miny, maxy, sy, h) * w, y1 = coord(y + 1, miny, maxy, sy, h) * w;
    Wide top = (load(page[y0 + x0]) * u16(16 - t) + load(page[y0 + x1]) * u16(t)) >> 4;
    Wide bot = (load(page[y1 + x0]) * u16(16 - t) + load(page[y1 + x1]) * u16(t)) >> 4;
    Wide val = (top * u16(16 - s) + bot * u16(s)) >> 4;
    return std::bit_cast<Pixel>(__builtin_convertvector(val, Bytes));
  }
};
static constexpr int N = W * H;
struct Shape {
  int source, bank, z, kind, root, first, scale;
  int l, r, t, b;
  int a0, a1;
  int texw, texh;
  int hasParent, diagonal;
  int corners[4][2];
};
__attribute__((always_inline)) inline int gap(Pixel a, Pixel b) {
  return std::max({abs(a.r - b.r), abs(a.g - b.g), abs(a.b - b.b)});
}
struct ActorView {
  u32 id, tag;
  int n, kind, bid, slot, role, member;
  float x, y, sx, raw;
  int lx, ly, flags;
  int pixels[3] = {}, weight[3] = {};
  int l = W, r = -1, t = H, b = -1, first = 0, parts = 0;
};
struct Note {
  vector<Shape> shapes;
  vector<ActorView> bodies;
  u16 top[N], body[N];
  u8 signal[N];
  u8 mesh[N];
  u16 now = 0, who = 0;
  unsigned base = 0x1597ac0;
  std::map<u32, u32> outer;
  std::map<u32, float> prex;
  bool is_node(u32 n) { return (n - 0x6b0250) < 0xa0000 && ((n - 0x6b0250) & 511) == 0; }
  // Owner lookup at field end is too late on a cut. Remember which
  // child submitted each GS packet before the next shot can reuse a node.
  bool capturing = false, bounds = false, restrict_nodes = false;
  // The shadow audit consumes draw rectangles, not the approximate
  // per-pixel owner map. Both images for a comparison use the same clip.
  bool shadow_audit = false;
  std::map<int, std::set<u32>> requests;
  int left = 0, right = W, top_y = 0, bottom_y = H;

  bool requested(u32 node) const {
    return !restrict_nodes || requests.at(current_frame).contains(node);
  }
  // All submitted parts contribute to the bounding rectangle, even those
  // at the centre. Intersect the scissor only after collecting geometry.
  bool region() {
    left = W;
    right = 0;
    top_y = H;
    bottom_y = 0;
    bool edge = false;
    for (const auto &s : shapes) {
      if (!s.root || !requested(bodies[s.root].n))
        continue;
      left = min(left, s.l - 2);
      right = max(right, s.r + 2);
      top_y = min(top_y, s.t / 2 - 2);
      bottom_y = max(bottom_y, s.b / 2 + 3);
      edge |= s.b >= 0 && s.t < 358 && ((s.l < 80 && s.r >= 0) || (s.l < 640 && s.r >= 560));
    }
    if (!edge)
      return false;
    shapes.resize(1);
    for (auto &v : bodies)
      v.parts = 0;
    now = who = 0;
    return true;
  }
  vector<int> owners;
  void submit(u32 p) {
    owners.resize(draws.size() + 1);
    owners.back() = find(p, int(ref<u32>(p + 60)));
  }
  void finish() {
    for (auto &a : bodies)
      if (a.kind == 128 || a.kind == 129)
        a.id = a.tag - audit.address;
  }
  int actor(u32 n) {
    auto it = outer.find(n);
    auto hdr = ref<u32>(n + 480);
    if (it != outer.end() && (!capturing || bodies[it->second].tag == hdr))
      return it->second;
    auto q = mem[hdr + 1];
    ActorView a{};
    a.n = n;
    a.tag = hdr;
    a.id = hdr - base;
    a.kind = q;
    a.x = ref<float>(n + 176);
    a.y = ref<float>(n + 180);
    a.sx = ref<float>(n + 128);
    a.raw = prex.contains(n) ? prex[n] : a.x;
    a.lx = ref<i16>(n + 400);
    a.ly = ref<i16>(n + 402);
    a.flags = mem[n + 430];
    a.role = mem[hdr + 4];
    a.member = mem[hdr + 5];
    a.slot = (mem[n + 11] & 1) * 4 + mem[n + 8];
    a.bid = ref<u32>(n + 232);
    bodies.push_back(a);
    return outer[n] = (int)bodies.size() - 1;
  }
  int find(u32 p, int bank) {
    u32 n = p - 400;
    if (!is_node(n))
      return 0;
    for (int i = 0; i < 48 && is_node(n); ++i) {
      u32 hdr = ref<u32>(n + 480);
      u8 q = mem[hdr + 1];
      if (q == 128 || q == 129)
        return actor(n);
      n = ref<u32>(n + 4);
    }
    if (bank < 8 && bank >= 0) {
      int delta = n - (0x685c80 + 48);
      if (delta >= 0 && delta < 5312 * 2 && ((delta % 5312) % 1296) == 0) {
        if (outer.contains(n))
          return outer[n];
        ActorView a{};
        a.n = n;
        a.kind = 16;
        a.tag = n;
        a.id = n;
        a.slot = (delta / 5312) * 4 + (delta % 5312) / 1296;
        a.raw = a.x = ref<float>(n + 176);
        a.y = ref<float>(n + 180);
        a.sx = ref<float>(n + 128);
        a.lx = ref<float>(n + 752);
        a.ly = ref<float>(n + 756);
        a.role = delta / 5312;
        bodies.push_back(a);
        return outer[n] = int(bodies.size()) - 1;
      }
    }
    return 0;
  }
  void start() {
    base = audit.id ? audit.address : 0x1597ac0;
    shapes.clear();
    bodies.clear();
    outer.clear();
    owners.clear();
    shapes.emplace_back();
    bodies.emplace_back();
    if (!shadow_audit) {
      memset(top, 0, sizeof(top));
      memset(body, 0, sizeof(body));
      memset(signal, 0, sizeof(signal));
      memset(mesh, 0, sizeof(mesh));
    }
    now = who = 0;
    for (auto &s : draws)
      if (s.type == 10 && is_node(s.p) && mem[s.pose + 1] <= 129)
        actor(s.p);
  }
  void shape(const Show &d, V *pt, int count, const Texture *tex, bool smooth) {
    Shape s{};
    const auto index = capturing ? size_t(&d - draws.data()) : 0;
    // The address of an individual part is also reusable. When probing
    // ownership, subtract precisely these draws, not a later use of d.p.
    s.source = capturing ? u32(index + 1) : d.p;
    s.z = pt[0].z;
    s.bank = d.type == 0 ? int(ref<u32>(d.p + 60)) : -1;
    if (d.type == 0 && capturing)
      s.root = owners.at(index);
    else
      s.root = d.type == 0 ? find(d.p, s.bank) : 0;
    who = s.root;
    if (who)
      bodies[who].parts++;
    s.kind = d.type == 1   ? 1
             : who         ? 2
             : d.type != 0 ? 3
             : tex         ? (s.z >= 0x81800 ? 4 : 5)
                           : (smooth ? 6 : 7);
    s.a0 = 255;
    s.l = 9999;
    s.r = -9999;
    s.t = 9999;
    s.b = -9999;
    for (int i = 0; i < count; i++) {
      int x = int(pt[i].x), y = int(pt[i].y * 2) + field_shift;
      s.l = min(x, s.l);
      s.r = max(x, s.r);
      s.t = min(y, s.t);
      s.b = max(y, s.b);
      s.a0 = min(s.a0, pt[i].color[3]);
      s.a1 = max(s.a1, pt[i].color[3]);
      if (i < 4) {
        s.corners[i][0] = x;
        s.corners[i][1] = y;
      }
    }
    s.texw = tex ? tex->w : 0;
    s.texh = tex ? tex->h : 0;
    s.hasParent = 0;
    if (d.type == 0 && is_node(d.p - 400)) {
      u32 hdr = ref<u32>(d.p + 80);
      s.hasParent = hdr >= base && hdr - base < 0x400000 ? hdr - base : 0;
    }
    s.diagonal =
        count >= 4 && (s.corners[0][0] != s.corners[2][0] || s.corners[1][0] != s.corners[3][0]);
    if (count < 4)
      s.diagonal = -1;
    now = u16(shapes.size());
    shapes.push_back(s);
  }
  __attribute__((always_inline)) inline void mark(int index, const Pixel &before,
                                                  const Pixel &after, int amount, int mode) {
    if (index / W >= 180)
      return;
    const int impact = gap(before, after);
    int dest = 128;
    if (mode < 0)
      dest = 0;
    else
      dest = ((mode >> 6 & 3) == 1 ? 128 : 0) + amount * ((mode & 3) == 1) -
             amount * ((mode >> 2 & 3) == 1);
    dest = std::min(128, abs(dest));
    if (shapes[now].kind == 1)
      mesh[index] = 1;
    if (impact >= 10 || dest <= 64)
      top[index] = now;
    if (who && impact >= 6) {
      body[index] = who;
      signal[index] = impact;
    } else if (body[index]) {
      signal[index] = signal[index] * dest >> 7;
      if (signal[index] < 6 ||
          (after.r >= 252 && after.g >= 252 && after.b >= 252 && dest == 128 && impact > 0))
        body[index] = 0;
    }
  }
};
static Note note;

struct Surface {
  Pixel color[N];
  u32 depth[N];
  u64 regs[128];
  void clear() {
    if (note.shadow_audit) {
      memset(regs, 0, sizeof(regs));
      if (!note.bounds)
        for (int y = note.top_y; y < note.bottom_y; ++y) {
          int lo = y * W + note.left;
          std::fill_n(color + lo, note.right - note.left, Pixel{});
          std::fill_n(depth + lo, note.right - note.left, 0);
        }
    } else
      memset(this, 0, sizeof(*this));
    regs[64] = (639ull << 16) | (223ull << 48);
  }
  // The two surfaces have independent depth and destination colour. Only
  // geometry and the incoming (textured) fragment can be shared. A hit
  // in one surface never implies the fragment passes in the other.
  template <bool paired>
  __attribute__((always_inline)) inline void shade(Surface *other, int hit, int index, int *ci, u32 prim, u32 z,
                                                   const Texture *tex, float u, float v) {
    const int test = regs[71];
    int *c = ci;
    int mod[4];
    if (tex) {
      Pixel q = tex->sample(u, v);
      for (int i = 0; i < 4; i++) {
        int t = (&q.r)[i];
        switch (tex->op) {
        case 0:
          mod[i] = min(255, t * c[i] >> 7);
          break;
        case 1:
          mod[i] = t;
          break;
        default:
          mod[i] = min(255, i == 3 ? t + (tex->op == 2 ? c[3] : 0) : (t * c[i] >> 7) + c[3]);
          break;
        }
      }
      if (!tex->alpha)
        mod[3] = ci[3];
      c = mod;
    }
    if ((test & 1) && c[3] == 0)
      return;
    if (hit & 1)
      blend(index, color[index], depth[index], c, prim, z);
    if (paired && (hit & 2))
      blend(index, other->color[index], other->depth[index], c, prim, z);
  }
  __attribute__((always_inline)) inline void blend(int index, Pixel &dst, u32 &zbuf, const int *c,
                                                   u32 prim, u32 z) {
    Pixel old = dst;
    int f = -1, frac = 128;
    int mode = regs[66] & 255;
    int k = (regs[66] >> 32) & 255;
    if ((prim & 64) && (!(regs[73] & 1) || c[3] >= 128)) {
      int s = (mode >> 4 & 3);
      int amount = s == 0 ? c[3] : s == 1 ? dst.a : k;
      f = mode;
      frac = amount;
      if (mode == 68 && amount == 128) {
        dst.r = c[0];
        dst.g = c[1];
        dst.b = c[2];
      } else if (mode == 68 || mode == 66 || mode == 72) {
        for (int i = 0; i < 3; i++) {
          int a = c[i], b = (&dst.r)[i];
          int val = mode == 68 ? a - b : mode == 66 ? -a : a;
          (&dst.r)[i] = clamp(b + ((val * amount) >> 7), 0, 255);
        }
      } else
        for (int i = 0; i < 3; i++) {
          int a = c[i], b = (&dst.r)[i];
          int val[4] = {a, b, 0, 0};
          int res = (((val[mode & 3] - val[(mode >> 2) & 3]) * amount) >> 7) + val[(mode >> 6) & 3];
          (&dst.r)[i] = clamp(res, 0, 255);
        }
    } else {
      dst.r = c[0];
      dst.g = c[1];
      dst.b = c[2];
    }
    dst.a = c[3];
    zbuf = z;
    if (analyze)
      note.mark(index, old, dst, frac, f);
  }
  template <bool paired>
  void raster(Surface *other, bool omit, const Show &show, u32 prim, V *vert, int count, const Texture *tex) {
    if (count < 2)
      return;
    bool spr = (prim & 7) == 6;
    if (spr) {
      if (count != 2)
        return;
      vert[3] = vert[1];
      vert[2] = vert[1];
      vert[1].y = vert[0].y;
      vert[1].v = vert[0].v;
      vert[2].x = vert[0].x;
      vert[2].u = vert[0].u;
      count = 4;
    }
    if (analyze)
      note.shape(show, vert, count, tex, prim & 8);
    auto sc = regs[64];
    if (note.bounds)
      return;
    const int xl = max(max(0, note.left), int(sc & 2047)), xr = min(min(W, note.right), int(sc >> 16 & 2047) + 1);
    const int yt = max(max(0, note.top_y), int(sc >> 32 & 2047)), yb = min(min(H, note.bottom_y), int(sc >> 48 & 2047) + 1);
    for (int j = 2; j < count; ++j) {
      auto &a = vert[j - 2], &b = vert[j - 1], &c = vert[j];
      const int minx = max(xl, (int)ceilf(min({a.x, b.x, c.x})));
      const int maxx = min(xr, (int)ceilf(max({a.x, b.x, c.x})));
      const int miny = max(yt, (int)ceilf(min({a.y, b.y, c.y})));
      const int maxy = min(yb, (int)ceilf(max({a.y, b.y, c.y})));
      if (minx >= maxx || miny >= maxy)
        continue;
      float rx = b.x - a.x, ry = b.y - a.y, sx = c.x - a.x, sy = c.y - a.y;
      float det = rx * sy - sx * ry;
      if (!det)
        continue;
      float inv = 1.f / det;
      auto own = [&](float dx, float dy) { return (dy ? dy < 0 : dx > 0) == (det > 0); };
      bool own0 = own(sx - rx, sy - ry), own1 = own(-sx, -sy), own2 = own(rx, ry);
      int test = (regs[71] >> 17 & 3);
      for (int y = miny; y < maxy; y++) {
#ifdef SRWZ_BAKED
        if (thumbnails && !(y & 1))
          continue;
#endif
        if (edge_only && !include_bands && y >= 180)
          break;
        if (bands_only && y < 182)
          continue;
        int lanes = edge_only ? (y >= 180 ? 2 : 3) : 1;
        for (int lane = 0; lane < lanes; lane++) {
          if (lane == 2 && (y % actor_step))
            continue;
          int d = lane == 2 ? actor_step : 1;
          int left = lanes == 1  ? minx
                     : lane == 0 ? minx
                     : lane == 1 ? max(minx, 518)
                                 : max((minx + actor_step - 1) & -actor_step, 124);
          int right = lanes == 1  ? maxx
                      : lane == 0 ? min(maxx, 124)
                      : lane == 1 ? maxx
                                  : min(maxx, 518);
#ifdef SRWZ_BAKED
          if (thumbnails) {
            left |= 1;
            d = 2;
          }
#endif
          for (int x = left; x < right; x += d) {
            const int i = y * W + x;
            const int hit = int(test < 2 || c.z >= depth[i]) |
                            ((paired && !omit && (test < 2 || c.z >= other->depth[i])) ? 2 : 0);
            if (!hit)
              continue;
            float m = (x - a.x) * sy - (y - a.y) * sx, n = rx * (y - a.y) - ry * (x - a.x);
            if (det > 0 ? (m < 0 || n < 0 || m + n > det) : (m > 0 || n > 0 || m + n < det))
              continue;
            if ((!own1 && !m) || (!own2 && !n) || (!own0 && m + n == det))
              continue;
            float f = m * inv, g = n * inv;
            int ci[4];
            int *color = c.color;
            if (prim & 8) {
              for (int t = 0; t < 4; t++)
                ci[t] =
                    int(a.color[t] + f * (b.color[t] - a.color[t]) + g * (c.color[t] - a.color[t]));
              color = ci;
            }
            float u = a.u + f * (b.u - a.u) + g * (c.u - a.u),
                  v = a.v + f * (b.v - a.v) + g * (c.v - a.v);
            shade<paired>(other, hit, i, color, prim, c.z, tex, u, v);
          }
        }
      }
    }
  }
  template <bool paired = false>
  void draw(Surface *other = nullptr) {
    clear();
    if constexpr (paired) {
      if (!other || other == this || analyze || !note.shadow_audit || note.bounds)
        abort();
      other->clear();
    }
    size_t bind = 0, which = 0;
    if (analyze && !note.capturing)
      note.start();
    const u32 end = ref<u32>(cursor);
    for (u32 p = begin; p < end;) {
      auto tag = ref<u64>(p), sel = ref<u64>(p + 8);
      auto cnt = (tag >> 60) ? (tag >> 60) : 16;
      auto times = tag & 32767;
      auto prim = (tag >> 47) & 2047;
      const auto hi = p;
      p += 16;
      V vs[18] = {};
      int j = 0;
      V last = {};
      if ((tag >> 58 & 3) || p + cnt * times * 16 > end) {
        fprintf(stderr, "unrecognized packet at %x %llx %llx end %x\n", p - 16, tag, sel, end);
        abort();
      }
      for (u32 l = 0; l < times; l++)
        for (u32 k = 0; k < cnt; k++, p += 16) {
          u32 op = sel >> (k * 4) & 15;
          auto a = (u32 *)(mem + p);
          switch (op) {
          case 14: {
            int reg = a[2] & 127;
            regs[reg] = ref<u64>(p);
            if (reg == 6)
              regs[22] = 0;
            break;
          }
          case 1:
            for (int z = 0; z < 4; z++)
              last.color[z] = a[z] & 255;
            break;
          case 3:
            last.u = (a[0] & 16383) / 16.f;
            last.v = (a[1] & 16383) / 16.f;
            break;
          case 4:
          case 5: {
            last.x = ((int)(a[0] & 65535) - 0x6c00) / 16.f;
            last.y = ((int)(a[1] & 65535) - 0x7900 - 8 * field_shift) / 16.f;
            last.z = a[2] & 0xffffff;
            if (j < 16)
              vs[j++] = last;
            break;
          }
          }
        }
      if (!j)
        continue;
      while (bind < bindings.size() && bindings[bind].at <= hi)
        bind++;
      Texture tex;
      if (prim & 16) {
        if (!bind)
          continue;
        tex.init(bindings[bind - 1], regs);
        if (!tex.w || !tex.h)
          continue;
      }
      while (which < draws.size() && (draws[which].type == 10 || draws[which].end <= hi))
        ++which;
      if (which >= draws.size() || hi < draws[which].start)
        continue;
      auto &show = draws[which];
      if (show.type == 3 || show.type == 2)
        continue;
      const bool omit = !hidden.empty() && show.type == 0 &&
                        hidden.contains(note.capturing ? u32(which + 1) : show.p);
      if (omit && !paired)
        continue;
      if ((prim & 16) && !(note.shadow_audit && note.bounds))
        tex.decode();
      raster<paired>(other, omit, show, prim, vs, j, prim & 16 ? &tex : nullptr);
    }
  }
};
static Surface surface;

// The game alternates GS XYOFFSET by eight subpixels between fields.
// The last three fields only inform reconstruction, never scene playback.
struct Display {
  Pixel prior[4][N] = {}, out[N * 2] = {};
  int idx = 0;
  static int gap(const Pixel &a, const Pixel &b) {
    return std::max({abs(a.r - b.r), abs(a.g - b.g), abs(a.b - b.b)});
  }
  void push(int field, const Pixel *source, bool produce) {
    idx = (idx + 1) % 4;
    memcpy(prior[idx], source, sizeof(prior[0]));
    if (!produce)
      return;
    const Pixel *pn = prior[(idx + 3) % 4], *older = prior[(idx + 2) % 4],
                *oldest = prior[(idx + 1) % 4];
    for (int y = bands_only ? 184 : 0; y < (edge_only && !include_bands ? 180 : H); y++) {
      int pos = y * W;
      memcpy(out + ((y * 2) + field) * W, source + pos, W * sizeof(Pixel));
      Pixel *line = out + ((y * 2) + 1 - field) * W;
      if ((y == 0 && field == 1) || (y == H - 1 && field == 0)) {
        memcpy(line, pn + pos, W * sizeof(Pixel));
        continue;
      }
      for (int x = 0; x < W; x++) {
        if (edge_only && x == 124)
          x = 518;
        int i = pos + x, high = i - W * field, low = high + W;
        auto h = source[high], l = source[low], p = pn[i];
        int m = std::max({gap(h, older[high]), gap(l, older[low]), gap(p, oldest[i])});
        int local = gap(h, l);
        if (m > 20 || (m > 0 && local <= 20 && gap(h, p) * 100 >= local * 90 + 204)) {
          for (int k = 0; k < 4; k++) {
            int s = (&h.r)[k] + (&l.r)[k];
            (&line[x].r)[k] = u8((s >> 1) + ((s & 3) == 3));
          }
        } else
          line[x] = p;
      }
    }
  }
};
static Display display;
