// Verify a moving shadow independently of the authored displacement tables.
// Measure the lines submitted by this field, never deinterlacer history.
// Removing one draw at a time also works under occluding objects and flashes.
struct ShadowOwners {
  struct Mark {
    u32 source, tag;
    int kind, role, member, slot;
    float x, y;
  };
  struct Box {
    int l = W, r = 0, t = H, b = 0;
    void add(const Shape &s) {
      // Round outwards, covering both GS field parities. Scissors and
      // transparency can remove pixels but cannot extend this rectangle.
      l = min(l, max(0, s.l - 2));
      r = max(r, min(W, s.r + 3));
      t = min(t, max(0, s.t / 2 - 2));
      b = max(b, min(184, s.b / 2 + 3));
    }
    bool empty() const { return l >= r || t >= b; }
    bool wing() const { return !empty() && (l < 80 || r > 560); }
  };
  struct Delta {
    int left = 0, right = 0, middle = 0, power = 0;
    void add(int x, int d) {
      if (d) {
        ++(x < 80 ? left : x >= 560 ? right : middle);
        power = max(power, d);
      }
    }
    bool visible() const { return left || middle || right; }
  };

  FILE *log = nullptr, *witnesses = nullptr;
  std::map<int, std::set<u32>> requests;
  vector<Mark> active;
  // At a camera cut, the game can release a parent and still submit
  // its last shadow sprite. Keep this stream independent of the ground
  // trace, which counts only submissions with a live script header.
  struct Released {
    u32 source, address;
    int previous, width, height;
  };
  FILE *releases = nullptr;
  vector<Released> released;
  int release_count = 0;
  int submitted = 0, compared = 0, emitted = 0;
  // Both passes can use the same submitted shapes. A small positive
  // witness must never replace an exact measurement of the full actor.
  std::map<std::pair<int, bool>, Delta> measured;
  FILE *edge = nullptr;
  int edge_count = 0, edge_fields = 0;
  bool open_edge(const char *path, const char *list, bool conflict) {
    if (conflict || getenv("GROUND_SKIP") || getenv("GROUND_PAIR") || getenv("SHADOW_FIELDS")
        || getenv("SHADOW_NEIGHBORS") || (list && getenv("SHADOW_OWNERS")))
      return false;
    if (list) {
      FILE *f = fopen(list, "r");
      if (!f)
        return false;
      int field;
      while (fscanf(f, "%d", &field) == 1)
        if (field < 1 || !requests.emplace(field, std::set<u32>{}).second)
          return false;
      if (!feof(f) || requests.empty() || fclose(f))
        return false;
    }
    if (!(edge = fopen(path, "w")))
      return false;
    note.shadow_audit = true;
    fprintf(stderr, "offline edge bodies 1\n");
    return true;
  }
  bool mounted(const ActorView &v) const {
    if (v.kind != 128 && v.kind != 129)
      return false;
    const bool common = tri_size > 1 && v.tag - tri_base < tri_size - 1;
    return common || (watch(v.tag) && watch(v.tag + 1));
  }
  // A rotated wing or a clipped part can put the centre of the whole
  // bounding box over empty space. In a large pose, try a few visible
  // part centres before rasterizing the entire screen. Only an actual
  // contribution inside the original aperture can end the search.
  bool interior_part(int index, const Box &box, Delta &pixels) {
    if (box.r <= 80 || box.l >= 560 || (box.r - box.l) * (box.b - box.t) < 4096)
      return false;
    struct Site {
      int area, x, y;
    };
    vector<Site> sites;
    std::set<u32> parts;
    for (const auto &s : note.shapes) {
      if (s.root != index)
        continue;
      parts.insert(s.source);
      int l = max(80, s.l), r = min(560, s.r);
      int t = max(0, s.t / 2), b = min(184, s.b / 2);
      if (l < r && t < b)
        sites.push_back({(r - l) * (b - t), (l + r) / 2, (t + b) / 2});
    }
    std::sort(sites.begin(), sites.end(), [](Site a, Site b) { return a.area > b.area; });
    vector<Site> tried;
    for (Site p : sites) {
      if (std::any_of(tried.begin(), tried.end(), [&](Site other) {
            return std::abs(p.x - other.x) < 10 && std::abs(p.y - other.y) < 5;
          }))
        continue;
      // Measure the actor as a whole, with blending and occlusion. A
      // weaker result cannot establish either absence or an edge visit.
      Box area{max(80, p.x - 10), min(560, p.x + 10), max(0, p.y - 5), min(184, p.y + 5)};
      Delta d = isolate(area, parts);
      if (d.middle >= 8 && d.power >= 8) {
        pixels = d;
        return true;
      }
      tried.push_back(p);
      if (tried.size() >= 6)
        break;
    }
    return false;
  }

  // A shot may reveal only one part of a returning unit for a few
  // fields while the entire 4:3 picture still has no such unit.
  void edge_measure() {
    vector<Box> bounds(note.bodies.size());
    for (const auto &s : note.shapes)
      if (s.root)
        bounds[s.root].add(s);
    for (int i = 1; i < int(note.bodies.size()); ++i) {
      const ActorView &v = note.bodies[i];
      if (!mounted(v))
        continue;
      auto &box = bounds[i];
      // A conservative box fully off stage is enough to establish
      // absence. An interior-only box cannot prove either absence
      // or a visible wing. It breaks the interval in the checker.
      int mode = box.empty() ? 0 : 1;
      Delta pixels;
      if (!box.empty() && (box.wing() || !requests.empty())) {
        bool interior = requests.empty() && (!log || witnesses) && box.l < 530 && box.r > 110;
        if (interior) {
          pixels = body(i, true);
          interior = pixels.middle >= 8 && pixels.power >= 8;
        }
        if (!interior && requests.empty() && witnesses)
          interior = interior_part(i, box, pixels);
        if (!interior)
          pixels = body(i, false);
        mode = interior ? 2 : 3;
      }
      fprintf(edge, "%d,%u,%d,%d,%d,%d,%d,%.4f,%.4f,%d,%d,%d,%d,%d,%d\n",
              current_frame, v.id, v.n, v.kind, v.role, v.member, v.slot, v.x - 2048.f, v.y - 2048.f,
              v.parts, mode, pixels.left, pixels.right, pixels.middle, pixels.power);
      ++edge_count;
    }
    note.left = note.top_y = 0;
    note.right = W;
    note.bottom_y = H;
  }

  bool open(bool conflict) {
    auto *fields = getenv("MOTION_FIELDS");
    if (auto *path = getenv("SHADOW_RELEASES")) {
      if (conflict || fields || getenv("SHADOW_FIELDS") || getenv("GROUND_SKIP") ||
          getenv("GROUND_PAIR") || !(releases = fopen(path, "w")))
        return false;
      note.shadow_audit = true;
      fprintf(stderr, "offline shadow releases 1\n");
    }
    if (auto *path = getenv("MOTION_BODIES")) {
      if (!open_edge(path, fields, conflict))
        return false;
    } else if (fields) {
      return false;
    }
    const char *targets = getenv("SHADOW_FIELDS");
    const char *path = getenv("SHADOW_OWNERS");
    const char *proof = getenv("SHADOW_WITNESSES");
    if (!path)
      return !targets && !proof && !getenv("SHADOW_NEIGHBORS");
    if (conflict || getenv("GROUND_SKIP") || getenv("GROUND_PAIR"))
      return false;
    if (targets) {
      FILE *f = fopen(targets, "r");
      if (!f)
        return false;
      int field;
      u32 tag;
      while (fscanf(f, "%d %u", &field, &tag) == 2)
        if (field < 1 || !requests[field].insert(tag).second)
          return false;
      if (!feof(f) || requests.empty() || fclose(f))
        return false;
    }
    log = fopen(path, "w");
    if (!log)
      return false;
    if (proof) {
      if (targets || !(witnesses = fopen(proof, "w")))
        return false;
      fprintf(stderr, "offline shadow witnesses 1\n");
    }
    if (const char *file = getenv("SHADOW_NEIGHBORS")) {
      if (!targets || !(layer = fopen(file, "w")))
        return false;
      fprintf(stderr, "offline shadow neighbors 1\n");
    }
    note.shadow_audit = true;
    fprintf(stderr, "offline shadow owners 1\n");
    return true;
  }
  bool start(int f) {
    if (!log && !edge && !releases)
      return false;
    active.clear();
    released.clear();
    return requests.empty() || requests.contains(f);
  }
  void submit(u32 parent, u32 header, u32 tag) {
    if (!log)
      return;
    ++submitted;
    if (!requests.empty() && (!note.capturing || !requests.at(current_frame).contains(tag)))
      return;
    active.push_back({u32(draws.size() + 1), tag, mem[header + 1], mem[header + 4], mem[header + 5],
                      (mem[parent + 11] & 1) * 4 + mem[parent + 8],
                      ref<float>(parent + 176) - 2048.f, ref<float>(parent + 180) - 2048.f});
  }

  // Each difference is a re-render of the same GS packets. The texture
  // samples, depth and blending are unchanged inside the conservative box.
  static Delta isolate(const Box &rect, const std::set<u32> &indices) {
    Delta d;
    if (rect.empty())
      return d;
    note.left = rect.l;
    note.right = rect.r;
    note.top_y = rect.t;
    note.bottom_y = rect.b;
    hidden = indices;
    // Record both outcomes of the same fragments. The excluded surface
    // skips only the requested draws, with independent depth and blending.
    surface.draw<true>(&excluded);
    hidden.clear();
    for (int y = rect.t; y < rect.b; y++)
      for (int x = rect.l; x < rect.r; x++) {
        int i = y * W + x;
        d.add(x, gap(surface.color[i], excluded.color[i]));
      }
    return d;
  }

  static bool related(const ActorView &v, const Mark &g) {
    if ((v.kind != 128 && v.kind != 129) || v.role != g.role || v.member != g.member)
      return false;
    const bool common = tri_size > 1 && v.tag - tri_base < tri_size - 1;
    return common || (watch(v.tag) && watch(v.tag + 1));
  }

  Delta body(int index, bool sample) {
    const auto key = std::pair(index, sample);
    if (auto it = measured.find(key); it != measured.end())
      return it->second;
    Box rect;
    std::set<u32> parts;
    for (const auto &s : note.shapes)
      if (s.root == index) {
        rect.add(s);
        parts.insert(s.source);
      }
    if (sample && !rect.empty()) {
      int x = (rect.l + rect.r) / 2, y = (rect.t + rect.b) / 2;
      rect.l = max(rect.l, x - 10);
      rect.r = min(rect.r, x + 10);
      rect.t = max(rect.t, y - 5);
      rect.b = min(rect.b, y + 5);
    }
    return measured[key] = isolate(rect, parts);
  }

  // A few real pixels suffice to prove presence. An empty sample proves
  // nothing: the full shadow and actor comparison must run in that case.
  bool visible_owner(const Mark &g, const Box &box) {
    int unique = 0;
    for (int i = 1; i < int(note.bodies.size()); ++i)
      if (related(note.bodies[i], g)) {
        if (unique)
          return false;
        unique = i;
      }
    if (!unique)
      return false;
    auto &v = note.bodies[unique];
    if (v.slot != g.slot || !v.parts || std::abs((v.x - 2048.f) - g.x) > 320)
      return false;
    Delta p = body(unique, true);
    if (p.left + p.right + p.middle < 8 || p.power < 8 ||
        (box.l < 80 && !p.left && !p.middle) || (box.r > 560 && !p.right && !p.middle))
      return false;
    fprintf(witnesses, "%d,%u,%u,%d,%d,%d,%d,%d\n", current_frame, g.tag,
            v.id, v.n, p.left, p.right, p.middle, p.power);
    return true;
  }

  FILE *layer = nullptr;
  void neighborhood(const Mark &g, const Box &box, const Delta &shade) {
    if (!layer || !shade.visible())
      return;
    // Test for *other* ways to paint the body. These are negative controls only:
    // smoke and full-screen wipes can also signal on the scripted picture bank.
    for (int side : {0, 1}) {
      if (!(side ? shade.right : shade.left))
        continue;
      Box window;
      window.l = side ? W - 152 : 0;
      window.r = side ? W : 152;
      window.t = 0;
      window.b = min(179, box.b + 16);
      std::set<u32> images, unknown;
      for (const auto &s : note.shapes) {
        if (!s.source || s.source == g.source)
          continue;
        Box b;
        b.add(s);
        if (b.empty() || b.l >= window.r || b.r <= window.l || b.t >= window.b)
          continue;
        if (s.root) {
          const auto &v = note.bodies[s.root];
          if (v.slot == g.slot && !related(v, g))
            unknown.insert(s.source);
        } else if (s.bank == 8) {
          images.insert(s.source);
        } else if (s.bank > 0 && s.bank != 11 && s.bank != 16) {
          unknown.insert(s.source);
        }
      }
      auto analyze_parts = [&](const std::set<u32> &ids) {
        if (ids.empty()) {
          fprintf(layer, ",0,0,0,0,0,0");
          return;
        }
        Delta d = isolate(window, ids);
        int strong = 0, wing = 0, high = 0;
        for (int y = window.t; y < window.b; ++y)
          for (int x = window.l; x < window.r; ++x) {
            const int i = y * W + x;
            int diff = gap(surface.color[i], excluded.color[i]);
            if (diff >= 8) {
              ++strong;
              if (x < 80 || x >= 560)
                ++wing;
              if (y < box.t)
                ++high;
            }
          }
        fprintf(layer, ",%d,%d,%d,%d,%d,%d", int(ids.size()), d.left + d.right + d.middle, d.power,
                strong, wing, high);
      };
      fprintf(layer, "%d,%u,%d,%d,%d,%d,%d", current_frame, g.tag, side, box.l, box.r, box.t, box.b);
      analyze_parts(images);
      analyze_parts(unknown);
      fputc('\n',layer);
    }
  }

  void measure() {
    // Ordinary stage shadows are submitted before the first weapon
    // clock and after the last. Still inspect a just released weapon
    // shadow even if there is no active clock on that field.
    if (!audit.live && !released.empty())
      std::erase_if(released, [](const Released &r) { return r.previous < 0; });
    bool actors = false;
    if (edge && audit.selected) {
      ++edge_fields;
      actors = std::any_of(note.bodies.begin(), note.bodies.end(),
                           [&](const ActorView &v) { return mounted(v); });
    }
    if (!actors && active.empty() && released.empty())
      return;
    measured.clear();
    note.bounds = analyze = true;
    surface.draw();
    note.bounds = analyze = false;
    if (actors)
      edge_measure();
    for (const auto &r : released) {
      Box box;
      for (const auto &s : note.shapes)
        if (s.source == r.source)
          box.add(s);
      const Delta d = isolate(box, {r.source});
      fprintf(releases, "%d,%u,%u,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d\n",
              current_frame, r.source, r.address, r.previous, r.width, r.height,
              box.l, box.r, box.t, box.b, d.left, d.right, d.middle, d.power);
      ++release_count;
    }
    for (const auto &g : active) {
      Box box;
      for (const auto &s : note.shapes)
        if (s.source == g.source)
          box.add(s);
      if (requests.empty() && !box.wing())
        continue;
      if (witnesses && visible_owner(g, box))
        continue;
      Delta shade = isolate(box, {g.source});
      ++compared;
      if (requests.empty() && !(shade.left || shade.right))
        continue;
      neighborhood(g, box, shade);
      ++emitted;
      fprintf(log, "%d,%u,%d,%d,%d,%d,%.4f,%.4f,%d,%d,%d,%d", current_frame, g.tag, g.kind,
              g.role, g.member, g.slot, g.x, g.y, shade.left, shade.right, shade.middle, shade.power);
      // The submitted slot and the authored member can differ for
      // all-target attacks. Preserve both, never join on screen side.
      for (int i = 1; i < int(note.bodies.size()); ++i) {
        const ActorView &v = note.bodies[i];
        if (!related(v, g))
          continue;
        const auto p = body(i, false);
        fprintf(log, ",%u,%d,%d,%.4f,%.4f,%d,%d,%d,%d,%d", v.id, v.n, v.slot,
                v.x - 2048.f, v.y - 2048.f, v.parts, p.left, p.right, p.middle, p.power);
      }
      fputc('\n', log);
    }
    note.left = note.top_y = 0;
    note.right = W;
    note.bottom_y = H;
  }
  bool close() {
    if (releases) {
      fprintf(releases, "end,%d\n", release_count);
      if (ferror(releases) || fclose(releases))
        return false;
    }
    if (edge) {
      fprintf(edge, "end,%d,%d\n", edge_fields, edge_count);
      if (ferror(edge) || fclose(edge))
        return false;
    }
    if (!log)
      return true;
    if (layer && (ferror(layer) || fclose(layer)))
      return false;
    if (witnesses && (ferror(witnesses) || fclose(witnesses)))
      return false;
    fprintf(log, "end,%d,%d,%d\n", submitted, compared, emitted);
    return !ferror(log) && fclose(log) == 0;
  }
} shadows;
