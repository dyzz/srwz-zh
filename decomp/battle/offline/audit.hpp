#include <map>
#include <set>
#include <tuple>
#include <string>
struct Audit {
  u32 id = 0, address = 0, size = 0, target_start = 0;
  int first = 0, last = 0, frames = 0, live = 0, ticks = 0, count = 0, point = 0, ended = 0;
  int loads = 0, attached = 0, turn = 0;
  u64 submits = 0, nodes = 0;
  std::map<u32, int> seqs;
  std::set<std::pair<int, int>> times;
  u32 max_end = 0;
  bool selected = false;
  FILE *events = nullptr;
  void start(u32 n) {
    id = n;
    target_start = ref<u32>(ref<u32>(0x5a2c38) + 4 * id);
    if (getenv("ROUTES"))
      events = fopen(getenv("ROUTES"), "w");
  }
  void request(u32 name, u32 off, u32 addr) {
    if (!id || name != 19)
      return;
    if (target_start == off) {
      int t = ref<u32>(0x75e6fc);
      ++loads;
      if (!address) {
        u32 c = ref<u32>(addr), last_chunk = addr + 8 * c;
        size = ref<u32>(addr + 4) + ref<u32>(last_chunk) + ref<u32>(last_chunk + 4);
        address = addr;
        turn = t;
      }
    }
  }
  void before() {
    live = 0;
    point = 0;
    auto ti = ref<u32>(0x75e6fc);
    auto t = 0x75dc00 + 468 * ti;
    selected = ti < 6 && ref<u32>(t) == 0x5a3940 && mem[t + 12] == 2;
  }
  void part(u32 p) {
    const u32 seq = ref<u32>(p + 264);
    if (id && selected && address && seq >= address && seq < address + size) {
      ++ticks;
      u32 off = seq - address;
      ++seqs[off];
      u32 time = ref<u16>(p + 268);
      times.insert({off, time});
      if (!live) {
        live = off;
        point = time;
      }
      if (events)
        fprintf(events, "%d,%u,%x,%u,%u,%u,%u,%u,%u,%u,%x\n", current_frame, id, p, off, time,
                mem[p + 256], mem[p + 258], mem[p + 280], mem[p + 283], ref<u16>(seq + 2),
                ref<u32>(ref<u32>(p + 260)) - address);
    }
  }
  void after() {
    if (!id || !selected)
      return;
    if (!first)
      first = current_frame;
    last = current_frame;
    frames++;
    count += live != 0;
    submits += draws.size();
    max_end = std::max(max_end, ref<u32>(cursor) - begin);
  }
  void finish() {
    if (events)
      fclose(events);
    printf("%u,%i,%i,%i,%i,%i,%i,%i,%i,%zu,%zu,%llu,%u,%u,%i\n", id, ended, turn, loads, first,
           last, frames, count, ticks, times.size(), seqs.size(), submits, max_end, size,
           current_frame);
  }
};
Audit audit;
