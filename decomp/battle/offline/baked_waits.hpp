// Optional ARMSX2 SW timing approximation, in 60 Hz fields, by file kind,
// request order, size and the context's active multi-actor sequence.
// Never reads runtime logs or emits sound. Preparation waits are synchronous.
// Each count includes the request field. In particular, voice bank readiness
// is polled, not decremented by the wall clock. The adapter passes SP bank IDs.
// This models background motion during loads. It does not promise timing on
// a particular drive. Stage loads and SP viewer loads have different
// latencies even with the same commands. Calibrate by route, never by
// weapon, pilot or cut-in. Original and Best share the stage path.
struct DiscTiming {
#ifdef SRWZ_MAINLINE
  static constexpr bool stage = true;
#else
  static constexpr bool stage = false;
#endif
  bool active = false, triple = false, back = false;
  int wait_bank = 0, previous = -1, last_face = -200;
  u32 weapon_bytes = 0;
  // Positions are relative to the voice archive, in 2 KiB sectors.
  // The two dialogue channels share one drive. Any intervening data
  // transfer invalidates the last voice position, even a new face.
  // Only enabled for a separately recorded short-seek sensitivity run.
  int near_lag = 0;
  int last_voice = -1;
  int voice_setup(u32 start, u32 size) {
    int sector = start / 2048;
    // Single-layer DVD. ARMSX2 CDVD_internal.h tbl_FastSeekDelta,
    // cdvdStartSeek: equality already incurs a full seek.
    constexpr int full_seek_sectors = 14764;
    bool near = last_voice >= 0 && std::abs(sector - last_voice) < full_seek_sectors;
    last_voice = int((uint64_t(start) + size) / 2048);
    if (near)
      return near_lag + (size >= 34 * 1024 ? 13 : size >= 22 * 1024 ? 12 : 11);
    return size >= 48 * 1024 ? 18 : 17;
  }
  static int weapon_wait(u32 size) {
    return 7 + int((size + 25000) / (stage ? 48000 : 52500));
  }
  void request(u32 id, u32 start, u32 size) {
    // The animation can add a local offset to the pilot's base portrait.
    // Record the file actually requested, also with timing disabled.
    if ((id == 22 || id == 24) && getenv("BAKED_ROOTS"))
      fprintf(stderr, "offline cut %d %s %u %u\n", current_frame, id == 22 ? "TCI" : "TICI", start, size);
    if (!active)
      return;
    last_voice = -1;
    int count = 1;
    switch (id) {
    case 25:
      triple = start != 0;
      count = start ? 8 : stage ? 13 : 12;
      break;
    case 21:
      count = previous == 21 ? 5 : (size >= 131500 ? 10 : 9);
      break;
    case 20:
      count = stage ? 11 : back ? 12 : 13;
      back = true;
      break;
    case 19:
      weapon_bytes = size;
      count = weapon_wait(size);
      break;
    case 18:
      count = previous == 18 ? (triple ? 7 : 3) : 7;
      break;
    case 24:
      count = 4;
      break;
    case 22:
      count = size < 170000 ? 6 : size < 215000 ? 7 : 8;
      break;
    }
    previous = id;
    wait_io = count;
  }
  void face(u32 count) {
    if (!active)
      return;
    last_voice = -1;
    // The portrait queue counts down. The last non-TRI request
    // can become ready on the same field as the preceding transfer.
    wait_io = 7;
    if (current_frame - last_face < 9)
      wait_io = count == 1 && !triple ? (stage ? 2 : 1) : 3;
    last_face = current_frame;
    if (verbose)
      fprintf(stderr, "face %d %d %d\n", current_frame, count, wait_io);
  }
  int bank_polls(u32 at, u32 name) const {
    // Ordinary SP attacks request TWP (19), the two sound bank entries,
    // then the actor (18). Estimate the entire interval with a single
    // rounding, subtract the TWP fields and three inter-request fields.
    // Only read the resident directory. Reject unknown layouts and sizes.
    if (triple || stage)
      return (triple ? 13 : 20) - 1;
    constexpr u32 table = 0x46cd18;
    if (previous != 19 || at != 1 || !weapon_bytes || weapon_bytes > 32 * 1024 * 1024 ||
        name >= 1000 || ref<u16>(table) != 0 || ref<u16>(table + 6) != 0 ||
        ref<u16>(table + 2) != 306 || ref<u16>(table + 4) != 2306)
      return 21;
    u32 entry = table + 8 + (306 + 2 * name) * 4;
    u32 begin = ref<u32>(entry), mid = ref<u32>(entry + 4), end = ref<u32>(entry + 8);
    if (mid < begin || end < mid || end == begin || end - begin > 2 * 1024 * 1024)
      return 21;
    constexpr uint64_t twp_rate = 47500, bank_rate = 37500;
    uint64_t work = weapon_bytes * bank_rate + (end - begin) * twp_rate;
    int total = 18 + int(work / (twp_rate * bank_rate));
    return total - 3 - weapon_wait(weapon_bytes);
  }
  void bank(u32 at, u32 name) {
    if (!active)
      return;
    last_voice = -1;
    wait_bank = bank_polls(at, name);
    if (verbose)
      fprintf(stderr, "bank %d %d %d %d\n", current_frame, at, name, wait_bank);
  }
  int busy() {
    if (!wait_bank)
      return 0;
    --wait_bank;
    return 1;
  }
} disc_timing;
