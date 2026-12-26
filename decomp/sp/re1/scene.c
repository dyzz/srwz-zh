#include "ee.h"
// 141fe0 switch, selected SP viewer cases. Return zero for states not covered
// here. 0x143bd8 phase 1 also has map-only returns to scenes 8 and 31; delegate
// those.
int gallery_scene(EE *e) {
  const u32 cursor = 0x5a2b58, ctx = 0x5a2c30;
  u32 result;
  switch (W(Scene)) {
  case 73:
    wr32(e, cursor, viewer_tick(e, W(cursor)));
    if (viewer_transition(e))
      wr32(e, Scene, 74);
    break;
  case 52:
  case 53:
    if (CALL(0x18b110, 0, 0, 0))
      break;
    if (W(Scene) == 52 && B(GP(30464))) {
      wr32(e, Scene, 53);
      break;
    }
    e->invoke(0x182e30, (s16)H(GP(30476)), 0, 0, 0, 3, 0);
    wr32(e, Scene, 56);
    break;
  case 56:
    wr32(e, Scene, 57);
    break;
  case 57:
    if (CALL(0x18b110, 0, 0, 0))
      break;
    CALL(0x18b100, 0, 0, 0);
    CALL(0x18c4e0, 0, 0, 0);
    CALL(0x13a3a0, 0, 0, 0);
    init_battle(e, ctx, 12224);
    wr32(e, Scene, W(Scene) + 1);
    break;
  case 58:
    CALL(0x13ad00, 0, 0, 0);
    CALL(0x13ce40, 0, 0, 0);
    wr32(e, cursor, drive_battle(e, W(cursor), &result));
    CALL(0x13b730, 0, 0, 0);
    if (!result)
      break;
    CALL(0x13a3a0, 0, 0, 0);
    wr16(e, GP(31248), 0);
    wr16(e, GP(30696), 0xffff);
    wr16(e, GP(31244), 8);
    CALL(0x18c4e0, 0, 0, 0);
    wr32(e, Scene, 93);
    break;
  case 93:
    if (W(ReturnScene) != 54)
      return 0;
    switch (H(GP(31248))) {
    case 0:
      if (CALL(0x18b110, 0, 0, 0))
        break;
      if (H(GP(31244)) == 8)
        CALL(0x183bb0, 0, 0, 0);
      wr16(e, GP(31244), H(GP(31244)) - 1);
      if (H(GP(31244)))
        break;
      CALL(0x182720, 0, 0, 0);
      CALL(0x18b100, 0, 0, 0);
      CALL(0x18aec0, 0, 0, 0);
      wr16(e, GP(30696), 0xffff);
      wr16(e, GP(31248), H(GP(31248)) + 1);
      break;
    case 1:
      if (!CALL(0x18b110, 0, 0, 0)) {
        wr32(e, 0x5a2bc0, 1);
        wr16(e, GP(31248), 2);
      }
      break;
    case 2:
      if (!CALL(0x18b110, 0, 0, 0)) {
        wr16(e, GP(31248), 0);
        wr32(e, Scene, W(ReturnScene));
      }
      break;
    }
    break;
  case 54:
    if (CALL(0x18b110, 0, 0, 0))
      break;
    e->invoke(0x81fef4, (s16)H(GP(30472)), 0, 0, 0, 3, 0);
    wr32(e, Scene, 55);
    break;
  case 55:
    if (CALL(0x18b110, 0, 0, 0))
      break;
    wr32(e, Scene, W(0x674150));
    wr32(e, ReturnScene, W(0x674158));
    CALL(0x1891a0, 0, 0, 0);
    if (B(GP(30464)) == 1)
      B(GP(30916)) = 0;
    CALL(0x1744e0, 0, 0, 0);
    break;
  default:
    return 0;
  }
  return 1;
}
