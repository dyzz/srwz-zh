#include "ee.h"
// 2f3c90. The two entry tables are indexed in units of bytes and words
// respectively. Keep the EE's 16-bit clock wrap. 0 holds this entry, 1
// advances, 2 finishes.
int advance(u8 *cursor, u8 dt, u16 duration, u8 first_repeat, u8 lo, u8 hi) {
  u16 t;
  memcpy(&t, cursor + 12, 2);
  t += dt;
  memcpy(cursor + 12, &t, 2);
  if (t < duration)
    return 0;
  // 002f3cd8 defaults a zero repeat to one before the zero check.
  (void)first_repeat;
  if (cursor[26])
    cursor[26]--;
  if (cursor[26]) {
    cursor[12] = cursor[13] = 0;
    return 0;
  }
  if (cursor[25] + 1 < hi - lo) {
    cursor[25]++;
    return 1;
  }
  return 2;
}
int tick_sequence(EE *e, u32 c, u8 dt) {
  u32 a = W(c + 16);
  return advance(e->ram + c, dt, H(W(c + 8) + 2), B(W(c + 20) + 1), B(a),
                 B(a + 4));
}
// 2ffc20. Final tick can stall while the owning layer is busy.
int tick_layer(EE *e, u32 pass, u32 layer, u32 owner) {
  u32 c = W(pass);
  if (H(c + 12) == H(W(c + 8) + 2) - 1 && layer == owner &&
      (W(pass + 20) || B(layer + 4357)))
    return 0;
  return tick_sequence(e, c, B(pass + 24));
}
// 2f3df0
void bind_sequence(EE *e, u32 c) {
  u32 item = W(c + 20) + 2 * B(c + 25), desc = W(c + 4);
  B(c + 26) = B(item + 1) ? B(item + 1) : 1;
  B(c + 27) = B(item);
  wr16(e, c + 12, 0);
  wr32(e, c + 8, W(desc + 16) + 4 * W(W(desc + 12) + 4 * B(c + 27)));
}
// 2f3e60
void reset_sequence(EE *e, u32 c) {
  u32 desc = W(c + 4), entry = W(desc + 4) + 4 * B(c + 24);
  wr32(e, c + 16, entry);
  wr32(e, c + 20, W(desc + 8) + 2 * B(entry));
  B(c + 25) = 0;
  bind_sequence(e, c);
}
// 2f3d60
int rewind_sequence(EE *e, u32 c) {
  u32 a = W(c + 16);
  if (B(a + 1) == 1) {
    // 002f3d74 sets v0 to 1 for the comparison. The taken branch
    // at 002f3d78 preserves it all the way to the return.
    wr16(e, c + 12, H(c + 12) - 1);
    return 1;
  }
  wr16(e, c + 12, 0);
  return B(a + 1) == 2 && B(a + 4) - B(a) != 1 ? 2 : 0;
}
