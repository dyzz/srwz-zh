// Optional diagnostic model. Uses only the MSH directory lengths and positions.
// No voice data or runtime telemetry is required for the estimate.
struct Timing {
  u32 sizes[65536]{};
#ifdef SRWZ_BAKED
  u32 offsets[65536]{};
  bool have_offsets = false;
#endif
  bool from_disc = false;
  FILE *log = nullptr;
  int lag = 0;
  void start() {
    if (const char *s = getenv("VOICE_TABLE")) {
      FILE *f = fopen(s, "rb");
      if (!f)
        abort();
      u32 h[3];
      if (fread(h, 4, 3, f) != 3 || h[2] >= 65536)
        abort();
      for (u32 i = 0; i < h[2]; i++) {
        u32 p[2];
        if (fread(p, 4, 2, f) != 2)
          abort();
        sizes[i] = p[0];
#ifdef SRWZ_BAKED
        offsets[i] = p[1];
#endif
      }
      fclose(f);
      from_disc = true;
#ifdef SRWZ_BAKED
      have_offsets = true;
#endif
    }
    if (const char *s = getenv("VOICE_LAG"))
      lag = atoi(s);
    if (const char *s = getenv("TIME_LOG"))
      log = fopen(s, "w");
  }
  int voice(int t, u32 sound, u32 channel) {
    int frames = 120;
    if (from_disc && sound < 65536 && sizes[sound]) {
      const u32 bytes = sizes[sound];
      // Keep the original diagnostic clock unless the optional load
      // model is enabled. The table contains 16-byte blocks, not sound.
      int rate = 22050, setup = 0;
#ifdef SRWZ_BAKED
      if (disc_timing.active) {
        rate = 24000;
        setup = have_offsets ? disc_timing.voice_setup(offsets[sound], bytes)
                             : bytes >= 48 * 1024 ? 18 : 17;
      }
#endif
      const double fields = double(bytes) * 28. / 16. * 60000. / 1001. / rate;
      frames = std::max(1, setup + lag + int(std::ceil(fields)));
    }
    if (log)
      fprintf(log, "sound,%d,%u,%u,%d\n", t, sound, channel, frames);
    return frames;
  }
  void track(int t, int active, int off, int clock) {
    if (!log || !active)
      return;
    auto p = 0x75d140;
    fprintf(log, "map,%d,%d,%d,%u,%u,%f", t, off, clock, ref<u32>(p + 512), ref<u32>(p + 516),
            ref<float>(p + 552));
    for (int i = 0; i < 8; i++)
      fprintf(log, ",%.3f", ref<float>(p + 8 * i));
    fputc('\n', log);
  }
} timing;
