#include "ee.h"
// 4b4330 -> label in 30e7b0 -> JAL target. Opcode 4 is the assertion path.
static const struct {
  u32 label, callee;
} handlers[51] = {
    {0x30e8b0, 0x307fd0}, {0x30e8c0, 0x308080}, {0x30e8d0, 0x308180},
    {0x30e8e0, 0x308250}, {0x30ebd0, 0},        {0x30e930, 0x30a8d0},
    {0x30e940, 0x30a950}, {0x30e8f0, 0x309bd0}, {0x30e900, 0x309c40},
    {0x30e910, 0x309ed0}, {0x30e920, 0x30a1c0}, {0x30e970, 0x30acb0},
    {0x30e960, 0x30b160}, {0x30e980, 0x30c450}, {0x30e990, 0x30c4a0},
    {0x30e9a0, 0x30aae0}, {0x30e9b0, 0x30b800}, {0x30e9c0, 0x30b8b0},
    {0x30e9d0, 0x30aa90}, {0x30e9e0, 0x30ab70}, {0x30e9f0, 0x30abd0},
    {0x30ea00, 0x30ac20}, {0x30ea10, 0x30ac90}, {0x30ea20, 0x3084b0},
    {0x30ea30, 0x308580}, {0x30ea40, 0x308680}, {0x30ea50, 0x308510},
    {0x30ea60, 0x308560}, {0x30eaf0, 0x308310}, {0x30ea80, 0x308ff0},
    {0x30ea90, 0x308b50}, {0x30eaa0, 0x3092e0}, {0x30eab0, 0x309520},
    {0x30eac0, 0x3094b0}, {0x30e950, 0x307f30}, {0x30ea70, 0x3086a0},
    {0x30ead0, 0x308d60}, {0x30eae0, 0x308f10}, {0x30eb00, 0x3083b0},
    {0x30eb10, 0x308450}, {0x30eb30, 0x30b470}, {0x30eb20, 0x30c890},
    {0x30eb40, 0x30d090}, {0x30eb50, 0x30b9a0}, {0x30eb60, 0x30bc90},
    {0x30eb70, 0x30c060}, {0x30eb80, 0x30c140}, {0x30eb90, 0x30cfa0},
    {0x30eba0, 0x30a8c0}, {0x30ebc0, 0x30c620}, {0x30ebb0, 0x307f20},
};
u32 opcode_label(u32 op) { return op < 51 ? handlers[op].label : 0x30ebd0; }
u32 opcode_target(u32 op) { return op < 51 ? handlers[op].callee : 0; }
static void bins(EE *e) {
  for (u32 i = 0; i < 1024; i++)
    CALL(0x2e8e40, Renderer + 5328 + 36 * i, 0, 0);
}
static void matrix(EE *e, u32 node, u32 src, u32 parent) {
  memcpy(e->ram + node + 32, e->ram + src, 192);
  CALL(0x2f4c20, node + 32, parent, 0);
}
static void update(EE *e, u32 node, u32 pc) {
  if (W(node + 4))
    CALL(pc, node, 0, 0);
}
// 301760. The two endpoints travel in f12/f13, outside the integer CALL
// interface. Mirror the stores in matching/battle/fade.c directly.
static void fade_to_black(EE *e, u32 mask) {
  const float values[5] = {0, 0, 0, 0, 1};
  B(mask + 16) = 1;
  memcpy(e->ram + mask + 288, values, sizeof(values));
  wr16(e, mask + 308, 15);
  wr16(e, mask + 310, 0);
}
// 30e7b0. The v4 test image redirects the first layer submit to 8c8c10.
u32 battle_tick(EE *e, u32 self) {
  matrix(e, self, 0x69bf50, 0);
  u32 handler = opcode_target(H(self + 224 + 8 * B(self + 1026)));
  if (handler)
    CALL(handler, self, 0, 0);
  else
    CALL(0x1a3578, 0x4b42f0, 0x4b4320, 3955);
  for (u32 i = 0; i < 2; i++) {
    u32 layer = self + 14976 + 4432 * i;
    if (!W(layer + 4))
      continue;
    bins(e);
    CALL(0x306650, layer, 0, 0);
    CALL(0x8c8c10, Renderer, 0, 0);
  }
  bins(e);
  e->invoke(0x2fd160, Renderer, W(0x487838), W(0x48783c), W(0x487840),
            W(0x487844), 0);
  for (int side = 0; side < 2; side++)
    for (int j = 0; j < 4; j++)
      CALL(0x303130, self + 1040 + 5312 * side + 1296 * j + 48, 0, 0);
  matrix(e, self + 11664, 0x69c190, self + 32);
  update(e, self + 11664, 0x307a70);
  update(e, self + 13264, 0x2ffb30);
  matrix(e, self + 14288, 0x69be90, self + 32);
  update(e, self + 14288, 0x301d70);
  matrix(e, self + 14656, 0x69be90, self + 32);
  update(e, self + 14656, 0x301960);
  u32 result = 0;
  if (W(0x75e740))
    result = 1;
  else if (B(Input + 4)) {
    if (!B(Input + 5)) {
      B(Input + 5) = 1;
      if (e->opacity(self + 14656) < 1.0f)
        fade_to_black(e, self + 14656);
    } else if (!B(Input + 2)) {
      CALL(0x2f2210, 0, 0, 0);
      result = B(Input + 4);
    }
  }
  CALL(0x2fd040, Renderer, 0, 0);
  return result;
}
// 2e9c10. Leave the v4 fast-forward wrapper at 450780 as an external call.
// Its normal path calls battle_tick at 4509ac. Return 0 continues, 1/2 leave.
u32 step_playback(EE *e) {
  B(0x75e751) = B(0x75e750) = 0;
  CALL(0x2fd840, Input, 0, 0);
  B(0x75e75c) = 1;
  u16 r = CALL(0x450780, Battle, 0, 0);
  assert(r <= 2);
  if (!r)
    return 0;
  CALL(0x30eff0, Battle, 0, 0);
  CALL(0x2ed3c0, Renderer, 0, 0);
  if (r == 2) {
    CALL(0x2f2eb0, 0x685850, 0, 0);
    CALL(0x183c10, 0, 0, 0);
    return 1;
  }
  if (!B(W(0x75a970) + 4289)) {
    CALL(0x18b100, 0, 0, 0);
    CALL(0x183bb0, 0, 0, 0);
    return 1;
  }
  int delta = (s8)B(Input);
  int32_t i = (int32_t)(W(0x685848) + delta);
  wr32(e, 0x685848, i);
  int32_t count = (int32_t)W(W(0x685864));
  if (delta < -1 || delta > 1) {
    if (i < 0)
      i = 0;
    else if (i >= count)
      i = count - 1;
    wr32(e, 0x685848, i);
  } else if (i < 0 || i >= count) {
    CALL(0x2f2eb0, 0x685850, 0, 0);
    CALL(0x183c10, 0, 0, 0);
    return 2;
  }
  wr32(e, Step, 0x2e9670);
  return 0;
}
// 2e9ee0
u32 drive_battle(EE *e, u32 cursor, u32 *status) {
  wr32(e, 0x68c9cc, cursor);
  *status =
      W(Step) == 0x2e9c10 ? step_playback(e) : CALL(W(Step), cursor, 0, 0);
  cursor = CALL(0x2fd8b0, W(0x68c9cc), 0, 0);
  wr32(e, 0x68c9cc, cursor);
  return cursor;
}

// 2e9df0. The SP viewer reaches the direct path. 2e95d0 prepares indexed
// playback.
void init_battle(EE *e, u32 context, u32 size) {
  wr32(e, 0x685838, ~0u);
  CALL(0x2ed070, Renderer, context, size);
  wr32(e, 0x75e760, 0);
  u32 obj = CALL(0x100560, 108, 0, 0);
  if (obj)
    obj = CALL(0x2fe130, obj, 0, 0);
  wr32(e, 0x75e760, obj);
  CALL(0x2f2210, 0, 0, 0);
  if (B(context + 4289)) {
    CALL(0x2e8fc0, 0x685850, W(0x75a970) + (B(context + 4290) ? 56 : 64), 0);
    wr32(e, 0x685848, 0);
    wr32(e, Step, 0x2e95d0);
  } else
    wr32(e, Step, 0x2e9670);
}
