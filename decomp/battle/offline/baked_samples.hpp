// The camera and its children do not necessarily advance together.
// Keep normal stride samples at the same fields even when asking for
// extra poses during long waits. The sampler cannot advance playback.
struct BakedSamples {
  int stride = 24, horizon = 12;
  int previous = -1, last = 0, held = 0;
  u32 last_pose = 0, last_clock = ~0u;
  std::vector<u32> seen;

  bool keep(int field, int label, u32 clock, u32 pose, bool terminal, bool waiting) {
    held = previous == label && last_clock == clock ? held + 1 : 0;
    const bool moving = pose != last_pose;
    last_pose = pose;
    last_clock = clock;
    // Short, moving tails are sampled by default. A whole wipe can
    // otherwise pass between two consecutive thumbnails.
    const bool ending = (terminal && !held) || (held >= 2 && held <= 12 && moving);
    bool extra = false;
    if (horizon > 12 && held <= horizon) {
      if (!held)
        seen.clear();
      // A normal clock takes two fields. If the cursor has not advanced
      // after both, keep the starting pose too, even in mid-shot.
      if (held == 1 && last != field - 1 && pose && waiting)
        extra = true;
      if ((!held || moving) && std::find(seen.begin(), seen.end(), pose) == seen.end()) {
        seen.push_back(pose);
        extra |= held > 12;
      }
    }
    if (!ending && previous == label && field - last < stride)
      return extra;
    last = field;
    previous = label;
    return true;
  }
};
