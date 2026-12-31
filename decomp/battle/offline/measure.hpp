#include <array>
struct Score {
  int straight = 0, x = 0, thin = 0, seam = 0, diag = 0, slope = 0, band = 0, dx = 0;
};
struct Plane {
  int kind = 0, x = 0, y = 0, tilt = 0, width = 0, height = 0, rows = 0, strong = 0, bright = 0;
  int tag = 0, z = 0, ax = 0, ay = 0, bx = 0, by = 0;
};
static constexpr int spitches[12] = {-75, -50, -38, -25, -16, -10, 10, 16, 25, 38, 50, 75};
struct Gauge {
  int shift[356][12];
  u8 hist[12][3602];
  u16 pred[85], seam[85];
  Gauge() {
    for (int y = 0; y < 356; y++)
      for (int k = 0; k < 12; k++) {
        double s = spitches[k];
        if (abs(spitches[k]) == 38)
          s = s * 37.5 / 38.;
        // A tie goes to even, depending on the parity of the starting X.
        shift[y][k] = int(std::round(-y * s * 2)) + 56000;
      }
  }
  Score measure(int right) {
    const Pixel *rgb = display.out;
    memset(hist, 0, sizeof(hist));
    memset(pred, 0, sizeof(pred));
    memset(seam, 0, sizeof(seam));
    Score q;
    for (int y = 0; y < 357; y++) {
      const int d = right ? -1 : 1;
      const auto *row = rgb + W * y + (right ? 639 : 0);
      int a = gap(row[0], row[d]), b = gap(row[d], row[2 * d]);
      for (int x = 2; x <= 120; x++) {
        int c = gap(row[x * d], row[(x + 1) * d]);
        int m = max(a, c);
        if (x <= 83 && b > 14 && 10 * b > 21 * m)
          ++pred[x];
        if (x <= 81 && min(a, b) > 24 && 5 * min(a, b) > 7 * gap(row[(x - 2) * d], row[x * d]))
          ++seam[x - 1];
        if (y < 356 && b > 22 && 100 * b > 165 * m) {
          int base = (y / 72) * 720;
          for (int k = 0; k < 12; k++) {
            const int t = x * 200 + shift[y][k];
            const int bin = (t + 99 + (t / 200 % 2)) / 200;
            const int j = base + bin;
            u8 *h = hist[k];
            ++h[j];
            const int peak = h[j] + max(h[j - 1], h[j + 1]);
            if (peak > q.diag) {
              q.diag = peak;
              q.dx = bin - 280;
              q.slope = spitches[k];
              q.band = y / 72;
            }
          }
        }
        a = b;
        b = c;
      }
    }
    for (int x = 2; x <= 83; x++)
      if (pred[x] > q.straight) {
        q.straight = pred[x];
        q.x = x;
      }
    for (int x = 1; x <= 80; x++)
      if (seam[x] > q.thin) {
        q.thin = seam[x];
        q.seam = x;
      }
    return q;
  }
};
static Gauge gauge;
struct Risk {
  int missing = 0, rows = 0, worst = 0, miny = 999, maxy = 0, clear = 0, hard = 0;
  int exp = 0, flash = 0, drawn = 0;
  Plane best, close;
  int grade = 0, grade2 = 0;
  void clear_field(int side) {
    int start = side ? 639 : 0, step = side ? -1 : 1;
    for (int y = 0; y < 179; y++) {
      int s = y * W + start, t = 0;
      // A true hole has no depth-writing fragment. Require a visible boundary
      // in the newly exposed region, ignoring unused rows of the HUD.
      if (surface.depth[s] == 0) {
        ++clear;
        while (t < 88 && surface.depth[s + step * t] == 0)
          ++t;
        if (t > 0 && t <= 83 &&
            gap(surface.color[s + step * (t - 1)], surface.color[s + step * t]) > 12) {
          missing += t;
          rows++;
          worst = max(worst, t);
          miny = min(miny, y);
          maxy = max(maxy, y);
        }
      }
      int l = 0;
      while (l < 88 && !note.mesh[s + step * l])
        ++l;
      if (l > 0 && l < 84) {
        int i = s + step * l;
        if (gap(surface.color[i], surface.color[i - step]) > 14 &&
            note.shapes[note.top[i]].kind == 1)
          ++hard;
      }
    }
  }
  void edge(int id, const Shape &s, int a, int b, int def, int side) {
    int x1 = s.corners[a][0], x2 = s.corners[b][0], y1 = s.corners[a][1], y2 = s.corners[b][1];
    if (abs(y1 - y2) < 12 || abs(x2 - x1) > 3 * abs(y1 - y2))
      return;
    if (side ? (max(x1, x2) < 553 || min(x1, x2) > 643) : (min(x1, x2) > 87 || max(x1, x2) < -3))
      return;
    if (y1 > y2) {
      std::swap(x1, x2);
      std::swap(y1, y2);
    }
    int rows = 0, strong = 0, bright = 0, xx = 0, yy = 0, edge = 0;
    for (int y = max(0, y1 / 2); y < min(179, (y2 + 2) / 2); y++) {
      int x = x1 + (x2 - x1) * (2 * y + field_shift - y1) / (y2 - y1);
      if (side ? (x < 554 || x > 641) : (x < -1 || x > 86))
        continue;
      if (x > 639)
        x = 639;
      if (x < 1)
        x = 1;
      int i = W * y + x;
      int power = 0;
      for (int j = max(1, x - 2); j <= min(639, x + 2); j++) {
        int p = W * y + j;
        if ((note.top[p] == id) == (note.top[p - 1] == id))
          continue;
        int w = gap(surface.color[p], surface.color[p - 1]);
        if (w > power)
          power = w;
      }
      if (power < 6)
        continue;
      if (!rows) {
        xx = x;
        yy = 2 * y;
      }
      ++rows;
      strong += power > 14;
      bright += power > 45;
      edge += power;
    }
    if (rows < 2)
      return;
    int w = s.r - s.l, h = s.b - s.t;
    Plane p{s.kind,     xx,          yy,  abs(x2 - x1), w,  h,  rows * 2, strong * 2,
            bright * 2, s.hasParent, s.z, x1,           y1, x2, y2};
    int rank = rows + strong * 2 + bright + (def ? 25 : 0) + min(55, w / 10);
    if (s.kind >= 4 && s.kind <= 7 && w >= 150 && h >= 75 && rank > grade2) {
      close = p;
      grade2 = rank;
    }
    if (!def)
      return;
    if (rank > grade) {
      best = p;
      grade = rank;
    }
  }
  void planes(int side) {
    for (int j = 1; j < int(note.shapes.size()); ++j) {
      auto &s = note.shapes[j];
      if (s.kind < 4 || s.diagonal < 0 || s.t > 346 || s.b < 12 || s.a1 < 4)
        continue;
      if ((!side && (s.l > 87 || s.r <= 0)) || (side && (s.r < 553 || s.l >= 640)))
        continue;
      int w = s.r - s.l, h = s.b - s.t;
      if (w < 125 || h < 48)
        continue;
      int big = (s.l <= 96 && s.r >= 544 && h >= 168) || (s.kind >= 6 && h >= 116 && w >= 352) ||
                (h >= 305 && w >= 380);
      for (auto [a, b] : std::array<std::pair<int, int>, 4>{{{0, 2}, {1, 3}, {0, 1}, {2, 3}}})
        edge(j, s, a, b, big, side);
    }
  }
};
static FILE *results = nullptr, *bodies = nullptr;
static Surface excluded;
// A centre-screen owner may cast into a margin. Check the complete
// requested instance before treating an edge mark as a detached shadow.
static bool whole_owner = false;
bool contribution(ActorView &v) {
  if (!attribution || !v.parts || (!whole_owner && fabsf(v.x - 2048.f) < 276))
    return false;
  // Re-rasterize WITHOUT this actor. Keeping the original depth or top
  // primitive alone would be wrong under whiteout, flashing and saturation.
  const int index = &v - note.bodies.data();
  bool overlaps = false;
  for (const auto &s : note.shapes)
    if (s.root == index) {
      hidden.insert(s.source);
      if (s.b >= 0 && s.t < 358 && ((s.l < 80 && s.r >= 0) || (s.l < 640 && s.r >= 560)))
        overlaps = true;
    }
  if (!overlaps && !whole_owner) {
    hidden.clear();
    return false;
  }
  analyze = false;
  excluded.draw();
  analyze = true;
  hidden.clear();
  v.l = W;
  v.r = -1;
  v.t = H;
  v.b = -1;
  std::fill_n(v.pixels, 3, 0);
  std::fill_n(v.weight, 3, 0);
  for (int y = 0; y < (whole_owner ? 184 : 179); y++) {
    for (int x = 0; x < W;) {
      int i = y * W + x;
      int power = gap(surface.color[i], excluded.color[i]);
      if (power > (whole_owner ? 0 : 8)) {
        int j = x < 80 ? 0 : x >= 560 ? 2 : 1;
        int weight = (edge_only && x >= 124 && x < 518) ? actor_step * actor_step : 1;
        v.pixels[j] += weight;
        v.weight[j] += weight * power;
        v.l = min(v.l, x);
        v.r = max(v.r, x);
        v.t = min(v.t, y);
        v.b = max(v.b, y);
      }
      if (edge_only && x >= 124 && x < 518)
        x = y % actor_step ? 518 : min(518, x + actor_step);
      else
        x++;
    }
  }
  return true;
}
static FILE *bands = nullptr;
void band_report() {
  fprintf(bands, "%d,%u,%d", current_frame, audit.live, audit.point);
  for (int side = 0; side <= 1; side++) {
    int across[81] = {}, avg = 0, d = side ? -1 : 1;
    for (int y = 370; y < 448; y++) {
      const Pixel *line = display.out + W * y + (side ? 639 : 0);
      int a = gap(line[0], line[d]), b = gap(line[d], line[2 * d]);
      for (int x = 2; x <= 78; x++) {
        int c = gap(line[x * d], line[(x + 1) * d]);
        if (b > 14 && 10 * b > 21 * max(a, c))
          ++across[x];
        if (x == 56)
          avg += b;
        a = b;
        b = c;
      }
    }
    auto best = std::max_element(across + 2, across + 79);
    fprintf(bands, ",%d,%d,%d,%d", int(best - across), *best, across[56], avg);
  }
  fputc('\n', bands);
}
void report_observation() {
  if (bands)
    band_report();
  if (bands_only)
    return;
  for (int y = 0; y < 179; y++) {
    for (int x = 0; x < W;) {
      const int i = y * W + x, id = note.body[i];
      if (id) {
        auto &v = note.bodies[id];
        int j = x < 80 ? 0 : x >= 560 ? 2 : 1;
        int weight = (edge_only && x >= 124 && x < 518) ? actor_step * actor_step : 1;
        v.pixels[j] += weight;
        v.weight[j] += weight * note.signal[i];
        v.l = min(v.l, x);
        v.r = max(v.r, x);
        v.t = min(v.t, y);
        v.b = max(v.b, y);
      }
      if (edge_only && x >= 124 && x < 518)
        x = y % actor_step ? 518 : min(518, x + actor_step);
      else
        x++;
    }
  }
  for (auto &v : note.bodies) {
    if (!v.n || !note.requested(v.n))
      continue;
    int l0 = v.pixels[0], m0 = v.pixels[1], r0 = v.pixels[2];
    int tested = contribution(v);
    fprintf(bodies,
            "%d,%u,%d,%x,%u,%d,%d,%d,%d,%d,%d,%d,%d,%.4f,%.4f,%.4f,%.4f,%d,%d,%d,%d,%d,%d,%d,%d,%d,"
            "%d,%d",
            current_frame, audit.live, audit.point, v.n, v.id, v.kind, v.slot, v.role, v.member,
            v.lx, v.ly, v.flags, int(v.bid != 0), v.raw, v.x, v.y, v.sx, v.parts, v.l, v.r, v.t,
            v.b, v.pixels[0], v.pixels[1], v.pixels[2], v.weight[0], v.weight[1], v.weight[2]);
    if (attribution)
      fprintf(bodies, ",%d,%d,%d,%d", tested, l0, m0, r0);
    fputc('\n', bodies);
  }
  if (getenv("ACTORS_ONLY"))
    return;
  fprintf(results, "%d,%u,%d,%d", current_frame, audit.live, audit.point, field_shift);
  for (int r = 0; r < 2; r++) {
    auto s = gauge.measure(r);
    Risk q;
    q.clear_field(r);
    q.planes(r);
    fprintf(results, ",%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d", s.straight, s.x, s.thin,
            s.seam, s.diag, s.slope, s.band, s.dx, q.missing, q.rows, q.worst, q.miny, q.maxy,
            q.clear, q.hard);
    for (auto p : {q.best, q.close}) {
      fprintf(results, ",%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d", p.kind, p.x, p.y, p.tilt,
              p.width, p.height, p.rows, p.strong, p.bright, p.tag, p.z, p.ax, p.ay, p.bx, p.by);
    }
  }
  fputc('\n', results);
}
