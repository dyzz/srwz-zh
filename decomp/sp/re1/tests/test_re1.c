#include "../ee.h"
#include <stdio.h>
static u8 memory[1 << 25];
static int error, draws, clears;
static float alpha = 1.0f;
static EE ctx;
static u32 invoke(u32 pc, u32 a, u32 b, u32 c, u32 d, u32 t0, u32 t1) {
  (void)b;
  (void)c;
  (void)d;
  (void)t0;
  (void)t1;
  switch (pc) {
  case 0x410260:
    return error;
  case 0x3e0de0:
    return 1;
  case 0x2ed070:
    wr32(&ctx, 0x75a970, b);
    break;
  case 0x2e9670:
    wr32(&ctx, Step, 0x2e9c10);
    break;
  case 0x450780:
    return battle_tick(&ctx, a);
  case 0x2fd040:
  case 0x8c8c10:
    draws++;
    break;
  case 0x2e8e40:
    clears++;
    break;
  }
  return 0;
}
static float opaque(u32 node) {
  assert(node == Battle + 14656);
  return alpha;
}
static void test_exit_fade(EE *e) {
  const u32 mask = Battle + 14656;
  memset(memory, 0, sizeof(memory));
  B(Input + 4) = 1;
  B(Input + 2) = 1;
  memset(&B(mask + 288), 0xee, 24);
  alpha = 0.5f;
  assert(battle_tick(e, Battle) == 0);
  assert(B(Input + 5) == 1 && B(mask + 16) == 1);
  assert(W(mask + 288) == 0 && W(mask + 292) == 0 && W(mask + 296) == 0);
  assert(W(mask + 300) == 0 && W(mask + 304) == 0x3f800000u);
  assert(H(mask + 308) == 15 && H(mask + 310) == 0);
  // A second pending tick must not restart the fade.
  wr16(e, mask + 310, 3);
  assert(battle_tick(e, Battle) == 0 && H(mask + 310) == 3);
  B(Input + 2) = 0;
  assert(battle_tick(e, Battle) == 1);
  B(Input + 5) = 0;
  alpha = 1.0f;
  assert(battle_tick(e, Battle) == 0 && H(mask + 310) == 3);
}
static void test_rewind(EE *e) {
  const u32 cursor = 0x100, group = 0x200;
  wr32(e, cursor + 16, group);
  B(group) = 5;
  B(group + 4) = 7;

  B(group + 1) = 1;
  wr16(e, cursor + 12, 7);
  assert(rewind_sequence(e, cursor) == 1 && H(cursor + 12) == 6);
  wr16(e, cursor + 12, 0);
  assert(rewind_sequence(e, cursor) == 1 && H(cursor + 12) == 0xffff);

  B(group + 1) = 2;
  assert(rewind_sequence(e, cursor) == 2 && H(cursor + 12) == 0);
  B(group + 4) = 6;
  wr16(e, cursor + 12, 7);
  assert(rewind_sequence(e, cursor) == 0 && H(cursor + 12) == 0);

  for (int mode = 0; mode <= 255; mode++) {
    if (mode == 1 || mode == 2)
      continue;
    B(group + 1) = mode;
    wr16(e, cursor + 12, 7);
    assert(rewind_sequence(e, cursor) == 0 && H(cursor + 12) == 0);
  }
}

int main(void) {
  EE *e = &ctx;
  ctx = (EE){memory, invoke, opaque};
  wr32(e, Scene, 73);
  wr32(e, ViewerPtr, 0xfb9000);
  B(0x763711) = 1;
  error = -1;
  assert(gallery_scene(e) && !B(0x763725) && W(Scene) == 73);
  error = 0;
  assert(gallery_scene(e) && B(0x763725) && B(GP(29644)) == 5);
  B(0x763711) = 0;
  assert(gallery_scene(e) && W(Scene) == 52 && W(ReturnScene) == 54);
  int expected[] = {56, 57, 58, 58};
  for (int i = 0; i < 4; i++) {
    assert(gallery_scene(e));
    assert(W(Scene) == (u32)expected[i]);
  }
  assert(W(Step) == 0x2e9c10);
  wr32(e, Battle + 14980, 1);
  B(Input + 4) = 1;
  assert(gallery_scene(e) && W(Scene) == 58 && B(Input + 5) == 1);
  assert(draws == 2 && clears == 2048);
  B(Input + 2) = 1;
  assert(gallery_scene(e) && W(Scene) == 58);
  B(Input + 2) = 0;
  assert(gallery_scene(e) && W(Scene) == 93);
  for (int i = 0; i < 10; i++)
    assert(gallery_scene(e));
  assert(W(Scene) == 54);
  assert(gallery_scene(e) && W(Scene) == 55);
  assert(gallery_scene(e) && W(Scene) == 73 && W(ReturnScene) == 0);
  test_exit_fade(e);
  test_rewind(e);
  u8 cursor[28] = {0};
  cursor[26] = 2;
  assert(advance(cursor, 1, 1, 1, 0, 2) == 0 && cursor[26] == 1);
  assert(advance(cursor, 1, 1, 1, 0, 2) == 1 && cursor[25] == 1);
  assert(advance(cursor, 1, 1, 1, 0, 2) == 2);
  cursor[26] = 1;
  assert(advance(cursor, 1, 1, 0, 0, 2) == 2 && cursor[26] == 0);
  assert(opcode_target(4) == 0 && opcode_label(51) == 0x30ebd0);
  s16 slots[] = {5, 8};
  s8 reasons[] = {0, 5};
  assert(!slot_allowed(8, 2, slots, reasons) &&
         slot_allowed(5, 2, slots, reasons));
  puts("RE1 host control-flow checks passed");
}
