// The parent can be recycled by the end of the field. Read the shadow
// dimensions and final transform when the game submits it to the GS.
struct Ground {
  FILE *log = nullptr;
  unsigned skip = ~0u;
  unsigned partner = ~0u;
  int partner_slot = -1;
  int first = 1;
  struct Last {
    int field, tag, width, height;
  };
  std::map<u32, Last> previous;
  bool include_released = false;
  // Both versions share the guest clock and GS packets, but never
  // the prior fields used for reconstructing a screenshot.
  std::unique_ptr<Display> pair;
  std::set<u32> omit;
  bool open(bool stills) {
    if (auto path = getenv("GROUND_TRACE")) {
      log = fopen(path, "w");
      if (!log)
        return false;
    }
    if (auto value = getenv("GROUND_SKIP")) {
      char rest;
      if (!stills || sscanf(value, "%u%c", &skip, &rest) != 1 || skip >= 0x2000000)
        return false;
    }
    if (auto value = getenv("GROUND_FROM")) {
      char rest;
      if (skip == ~0u || sscanf(value, "%d%c", &first, &rest) != 1 || first < 1)
        return false;
      fprintf(stderr, "offline ground from %d\n", first);
    }
    if (auto flag = getenv("GROUND_PAIR")) {
      if (std::string(flag) != "1" || skip == ~0u)
        return false;
      pair = std::make_unique<Display>();
      fprintf(stderr, "offline paired ground 1\n");
    }
    if (auto flag = getenv("GROUND_RELEASED")) {
      if (std::string(flag) != "1" || skip == ~0u)
        return false;
      include_released = true;
      fprintf(stderr, "offline ground released 1\n");
    }
    if (auto value = getenv("GROUND_PARTNER")) {
      char rest;
      if (!pair || sscanf(value, "%u,%d%c", &partner, &partner_slot, &rest) != 2 ||
          partner >= 0x2000000 || partner_slot < 0 || partner_slot > 7 || partner == skip)
        return false;
      fprintf(stderr, "offline ground partner %u,%d\n", partner, partner_slot);
    }
    return true;
  }
  void suppress(u32 p) {
    (pair ? omit : hidden).insert(note.capturing ? u32(draws.size() + 1) : p);
  }
  void before() {
    if (pair)
      omit.clear();
    else if (skip != ~0u)
      hidden.clear();
  }
  void submit(u32 p) {
    if ((!log && skip == ~0u && !note.shadow_audit) || !audit.selected || p < 224 ||
        p > 0x2000000 - 68 || ref<u32>(p + 60) != 11)
      return;
    const u32 shadow = p - 224;
    const u32 parent = ref<u32>(shadow + 4);
    if (mem[shadow + 17] != 10)
      return;
    const int width = ref<u16>(shadow + 288), height = ref<u16>(shadow + 290);
    if (!note.is_node(parent) || ref<u32>(parent + 232) != shadow) {
      // A pointer alone is not an identity. Keep the prior header as
      // a hint only for an immediate handoff with matching dimensions.
      // Measure the actual GS draw even when the hint is unavailable.
      if (shadows.releases || include_released) {
        int hint = -1;
        if (auto it = previous.find(p); it != previous.end()) {
          const Last &last = it->second;
          if (last.field + 1 == current_frame && last.width == width && last.height == height)
            hint = last.tag;
        }
        if (shadows.releases)
          shadows.released.push_back({u32(draws.size() + 1), p, hint, width, height});
        if (include_released && hint >= 0 && unsigned(hint) == skip && current_frame >= first)
          suppress(p);
      }
      return;
    }
    const u32 header = ref<u32>(parent + 480);
    // A common camera is outside the selected TWP. Use the same
    // relative tag as the actor recorder, including in a TRI stage.
    const bool common = tri_size > 1 && header - tri_base < tri_size - 1;
    if (header >= 0x20000000 - 1 || (!common && (!watch(header) || !watch(header + 1))))
      return;
    const unsigned kind = mem[header + 1];
    if (kind != 130 && kind != 131)
      return;
    const unsigned tag = relative(header);
    if (shadows.releases || include_released)
      previous[p] = {current_frame, int(tag), width, height};
    if (note.shadow_audit)
      shadows.submit(parent, header, tag);
    if (log)
      fprintf(log, "%d,%u,%u,%u,%u,%u,%u,%u,%.4f,%.4f,%.4f,%.4f\n",
              current_frame, tag, kind, unsigned(mem[p + 23]),
              unsigned(ref<u16>(shadow + 288)), unsigned(ref<u16>(shadow + 290)),
              unsigned(mem[parent + 11]), unsigned(mem[parent + 8]),
              ref<float>(parent + 176) - 2048.f, ref<float>(parent + 180) - 2048.f,
              ref<float>(parent + 128), ref<float>(parent + 148));
    // Omit just the raster draw. The guest still ticks the actor, submits
    // the command and updates its state, including on interlaced fields.
    if (tag == skip && current_frame >= first)
      suppress(p);
  }
  void second(int field, bool produce) {
    // For intentional joint departures, remove just the actor's draws
    // alongside its shadow. Use ownership captured at submission time.
    if (partner != ~0u && current_frame >= first)
      for (size_t i = 0; i < note.owners.size(); ++i)
        if (int index = note.owners[i]) {
          const auto &v = note.bodies[index];
          if (v.id == partner && v.slot == partner_slot)
            omit.insert(u32(i + 1));
        }
    if (omit.empty()) {
      pair->push(field, surface.color, produce);
    } else {
      hidden.swap(omit);
      excluded.draw();
      hidden.swap(omit);
      pair->push(field, excluded.color, produce);
    }
  }
  bool close() {
    if (!log)
      return true;
    bool ok = !ferror(log);
    return fclose(log) == 0 && ok;
  }
} ground;
