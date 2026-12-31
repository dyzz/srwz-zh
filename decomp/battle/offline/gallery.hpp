#include "baked_samples.hpp"

// Optional single-field contact samples from the current baked animation.
// This path has no say in playback. ROOTS is recorded even without images.
// Full resolution inspection uses BAKED_STILLS or MEASURE separately.
struct Gallery {
  FILE *images = nullptr, *roots = nullptr, *tiles = nullptr;
  u32 textured = 0, missing = 0, unknown = 0;
  u32 group, seq, time, cut, cut_time;
  u32 camera = 0, child_pose;
  BakedSamples sampling;
  bool terminal;
  void start() {
    if (const char *p = getenv("BAKED_TEXTURES"))
      if (!(tiles = fopen(p, "w")))
        abort();
    if (const char *p = getenv("BAKED_ROOTS"))
      if (!(roots = fopen(p, "w")))
        abort();
    if (const char *p = getenv("BAKED_GALLERY")) {
      if (!audit.id || analyze || !(images = fopen(p, "wb")))
        abort();
      if (const char *q = getenv("BAKED_STRIDE"))
        sampling.stride = atoi(q);
      if (const char *q = getenv("BAKED_HOLD_FIELDS"))
        sampling.horizon = atoi(q);
      if (sampling.stride < 1 || sampling.horizon < 12 || sampling.horizon > 360)
        abort();
      if (sampling.horizon > 12)
        fprintf(stderr, "offline hold fields %d\n", sampling.horizon);
    }
  }
  void before() {
    group = seq = time = cut = cut_time = ~0u;
    terminal = false;
    child_pose = 0;
  }
  void part(u32 p) {
    if (!audit.selected || !(roots || images || tiles))
      return;
    // The outermost scene is bank 2. A TRICMN camera has its own
    // timeline, outside the TWP address range. Bank 7 is standard TCI.
    u32 bank = mem[p + 256];
    if (bank == 2 && group == ~0u) {
      camera = p;
      group = mem[p + 280];
      seq = mem[p + 283];
      time = ref<u16>(p + 268);
      u32 script = ref<u32>(p + 264);
      terminal = images && watch(script) && time + 1 == ref<u16>(script + 2);
    }
    if (images && bank >= 3 && bank != 7)
      child_pose = (child_pose * 31 + ref<u32>(p + 264)) * 31 + ref<u16>(p + 268);
    if (bank == 7 && cut == ~0u) {
      cut = mem[p + 283];
      cut_time = ref<u16>(p + 268);
    }
  }
  void close() {
    if (tiles) {
      fprintf(tiles, "total,%u,%u,%u\n", textured, missing, unknown);
      if (fclose(tiles))
        abort();
    }
    if (images && fclose(images))
      abort();
    if (roots && fclose(roots))
      abort();
  }
  void observe(int parity);
  void texture(u32 p, u32 first, u32 end);
} gallery;

// Match the lookup used by this exact emit_sprite call. A key may belong
// to a camera that never runs, be hidden, or reference another bank.
// A stale pointer in an unused slot is not evidence of a valid texture.
void Gallery::texture(u32 p, u32 first, u32 end) {
  if (!tiles || !audit.selected || first == end || bindings.empty())
    return;
  const auto &b = bindings.back();
  if (b.at < first || b.at >= end)
    return;
  ++textured;
  const u32 picture = (mem[p + 47] >> 2) & 15, palette = mem[p + 46] & 7;
  const u32 base = last_entry - picture * 8;
  // ak.h: Texture has eight entries, eight CLUT pointers and a header.
  if (base >= 0x02000000 - 100 || base + 64 + palette * 4 != last_palette) {
    ++unknown;
    return;
  }
  const u32 head = ref<u32>(base + 96), info = ref<u32>(base);
  // Assets may be in the EE snapshot or in the probe's private heap.
  auto readable = [](u32 addr, u32 size) {
    return (addr && addr <= 0x02000000 - size) || (addr >= 0x03000000 && addr <= heap - size);
  };
  const bool valid = readable(head, 8) && readable(info, 16);
  const u32 pages = valid ? ref<u16>(head + 6) : 0;
  const u32 palettes = valid ? (u32(ref<u16>(info + 14)) + 255) / 256 : 0;
  if (picture < pages && picture < 8 && palette < palettes && b.info && b.px && b.clut)
    return;
  if (++missing > 128) // bound diagnostics, still count all failed lookups
    return;
  u32 track = note.is_node(p - 400) ? ref<u32>(p + 80) : 0;
  fprintf(tiles, "%d,%d,%d,%d,%d,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",
          current_frame, int(group), int(seq), int(time), audit.point, ref<u32>(p + 60),
          mem[p + 47] & 3u, picture, palette, pages, palettes, watch(track) ? relative(track) : ~0u,
          head, b.info, b.px, b.clut, p);
}

void Gallery::observe(int parity) {
  if (!audit.selected || group == ~0u)
    return;
  if (roots)
    fprintf(roots, "%d,%u,%u,%u,%d,%d,%d,%d,%zu\n", current_frame, group, seq,
            time, int(cut), int(cut_time), audit.live, audit.point, draws.size());
  if (!images)
    return;
  const int label = int(group << 16 | seq << 8 | (cut + 1));
  const bool waiting = sampling.horizon > 12 && ref<u16>(camera + 268) == time;
  if (!sampling.keep(current_frame, label, time, child_pose, terminal, waiting))
    return;
  field_shift = (parity + current_frame) & 1;
  thumbnails = true;
  surface.draw();
  thumbnails = false;
  u32 header[] = {u32(current_frame), group, seq, time, cut, cut_time, u32(audit.live), u32(audit.point)};
  Pixel buf[H / 2][W / 2];
  for (int y = 0; y < H / 2; ++y)
    for (int x = 0; x < W / 2; ++x)
      buf[y][x] = surface.color[(2 * y + 1) * W + 2 * x + 1];
  if (fwrite(header, sizeof(header), 1, images) != 1 || fwrite(buf, sizeof(buf), 1, images) != 1)
    abort();
}
