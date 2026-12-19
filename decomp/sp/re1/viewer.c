#include "ee.h"

typedef struct {
  u8 flags[8];
  struct {
    s16 unit, variant, pilot, mode;
    u32 aux;
  } member[5];
  s8 slot;
  u8 tail[7];
} Side;
typedef struct {
  Side side[2];
  u8 config[8];
} Selection;
_Static_assert(sizeof(Side) == 76 && offsetof(Side, slot) == 68 &&
                   sizeof(Selection) == 160,
               "SP selection");
_Static_assert(offsetof(Side, member[0].pilot) == 12, "pilot");

// 4326f0. Record zero is a real table address. Enumeration separately skips it.
u32 weapon_record(EE *e, s16 unit, s16 slot) {
  if (unit == -1 || slot == -1 || slot >= 21)
    return 0;
  return 0x79aa00 + 40 * (s16)H(0x791e00 + unit * 42 + slot * 2);
}
// 432fd0. Combination groups have five 8-byte entries; only initiators have +4
// != 0.
u32 combo_entry(EE *e, s16 unit, s16 slot, s16 nth) {
  for (u32 row = W(0x7639f0); H(row) != 0xffff; row += 40) {
    for (u32 p = row; H(p) != 0xffff; p += 8) {
      if ((s16)H(p) == unit && (s16)H(p + 2) == slot && H(p + 4) && nth-- == 0)
        return p;
    }
  }
  return 0;
}
// 432580. Native slot order, before sorting and situational checks in 435ec0.
int weapon_slots(EE *e, s16 unit, s16 out[21]) {
  int n = 0;
  for (int s = 0; s < 21; s++)
    out[s] = -1;
  if (unit < 0)
    return 0;
  for (int s = 0; s < 21; s++) {
    if (!H(0x791e00 + 42 * unit + 2 * s))
      continue;
    u32 w = weapon_record(e, unit, s);
    if (!H(w + 10) || B(w + 27))
      continue;
    if (B(w + 26) & 16) {
      u32 p = combo_entry(e, unit, s, 0);
      if (!p || !H(p + 4))
        continue;
    }
    out[n++] = s;
  }
  return n;
}
// 432a70
u8 attack_flags(EE *e, s16 unit, s16 slot) {
  if (slot < 0 || slot >= 21)
    return 0;
  u32 w = weapon_record(e, unit, slot);
  if (!w)
    return 0;
  u8 v = B(w + 26);
  return ((v & 8) >> 3) | (v & 6) | ((v & 16) >> 1);
}
// 4342f0..43433c. 435ec0 returns parallel arrays in caller stack +80 and +48.
int slot_allowed(s16 desired, int count, const s16 *slots, const s8 *reason) {
  for (int i = 0; i < count; i++)
    if (slots[i] == desired)
      return reason[i] == 0;
  return 0;
}
// 4142b0. Values 21..25 encode special viewer options.
int pack_order(EE *e, u32 dst, s8 slot, u32 source) {
  B(dst) = 1;
  if (slot < 0 || slot > 25)
    slot = 25;
  switch (slot) {
  case 25:
    B(dst + 1) = 1;
    break;
  case 24:
    B(dst + 1) = 2;
    break;
  case 23:
    B(dst + 1) = 6;
    break;
  case 22:
  case 21:
    B(dst + 1) = (H(GP(31284)) & 1) ? 4 : 5;
    break;
  default:
    B(dst + 1) = 0;
    B(dst + 2) = slot;
    B(dst + 3) = B(source) & 15;
    B(dst + 4) = (B(source) >> 4) & 7;
    B(dst + 5) = B(source) >> 7;
    return 1;
  }
  return 0;
}
// 430db0 / 4311f0
void viewer_push(EE *e, u8 code) {
  s8 i = (s8)++B(0x763719);
  B(0x763711 + i) = code;
  B(0x763710) = 0;
}
u8 viewer_top(EE *e) { return B(0x763711 + (s8)B(0x763719)); }
// 430cf0 / 430d10
static void reset_viewer(EE *e) {
  B(0x763724) = B(0x763725) = B(0x76371b) = 0;
  B(0x763719) = 255;
  memset(e->ram + 0x763726, 0, 9);
  B(0x7637ce) = B(0x76386e) = 0;
  viewer_push(e, 0);
  CALL(0x412f20, W(ViewerPtr), 0, 0);
}
// 42f990. Do not conflate the menu error record with the return code.
u32 viewer_confirm(EE *e, u32 cursor) {
  u32 error = CALL(0x410260, W(ViewerPtr), 0, 0);
  CALL(0x4114d0, W(ViewerPtr), 0, 0);
  if (error) {
    CALL(0x3c1520, 6, 0, 0);
    CALL(0x414ba0, 0, 0, 0);
    CALL(0x430df0, 0, 0, 0);
  } else {
    CALL(0x3c1520, 19, 0, 0);
    CALL(0x1d83f0, W(0x630900), 0, 0);
    CALL(0x431260, 0, 0, 0);
    B(0x763725) = 1;
  }
  return cursor;
}
// 431c80. Adjacent blocks copied by lq/lw/lh/lb loops; last byte is 0x62517d.
u32 viewer_tick(EE *e, u32 cursor) {
  memcpy(e->ram + 0x763870, e->ram + 0x625000, 0x17e);
  CALL(0x33ae10, 0, 0, 0);
  if (B(GP(29644)))
    CALL(0x42ea90, 0, 0, 0);
  CALL(0x414d60, 0, 0, 0);
  u8 menu = viewer_top(e);
  B(GP(29656)) = B(GP(29652)) = 0;
  if (menu != 3 && menu != 4) {
    cursor = CALL(0x423c00, cursor, 0, 0);
    if (menu)
      CALL(0x370530, 0, 0, 0);
  }
  cursor = CALL(0x431300, cursor, 0, 0);
  if (B(GP(29652)) == 1) {
    CALL(0x42ea90, 0, 0, 0);
    CALL(0x370520, 0, 0, 0);
    CALL(0x3702d0, 0, 0, 0);
  }
  assert(menu < 16);
  cursor = menu == 1 ? viewer_confirm(e, cursor)
                     : CALL(W(0x4a0970 + 4 * menu), cursor, 0, 0);
  cursor = CALL(0x414cf0, cursor, 0, 0);
  CALL(0x371750, 0, 0, 0);
  CALL(0x13b730, 0, 0, 0);
  CALL(0x13a3a0, 0, 0, 0);
  return cursor;
}
// 440720
static void launch(EE *e, u32 request) {
  CALL(0x4461c0, request, 0x763a60, 0);
  wr16(e, GP(30472), 99);
  wr32(e, 0x674150, W(Scene));
  wr32(e, Scene, 52);
  wr32(e, 0x674158, W(ReturnScene));
  wr32(e, ReturnScene, 54);
}
// 432090
static void fade(EE *e, u32 type, u32 duration, u32 from, u32 to) {
  e->invoke(0x3e0c60, type, duration, 99, from, to, 0);
}
u32 viewer_transition(EE *e) {
  u8 *phase = &B(GP(29644));
  if (*phase == 1) {
    CALL(0x1740e0, 0, 0, 0);
    fade(e, 18, 0, ~0u, ~0u);
    *phase = 2;
    return 0;
  }
  if (*phase == 2 && !(u16)CALL(0x1d8290, W(0x630900), 0, 0)) {
    fade(e, 1, 30, 128, 0);
    *phase = 3;
  }
  if (*phase) {
    CALL(0x370520, 0, 0, 0);
    CALL(0x3702d0, 0, 0, 0);
    if (CALL(0x3e0de0, 0, 0, 0) != 1)
      return 0;
    switch (*phase) {
    case 3:
      *phase = 0;
      break;
    case 4:
      fade(e, 18, 0, ~0u, ~0u);
      return 1;
    case 5:
      if (!(u16)CALL(0x1d8290, W(0x630900), 0, 0)) {
        launch(e, W(ViewerPtr) + 318);
        reset_viewer(e);
        *phase = 1;
      }
      fade(e, 18, 0, ~0u, ~0u);
      break;
    }
  } else {
    if (B(0x763725)) {
      fade(e, 2, 30, 0, 128);
      *phase = 5;
    }
    if (B(0x763724)) {
      fade(e, 2, 30, 0, 128);
      CALL(0x1d83f0, W(0x630900), 0, 0);
      *phase = 4;
    }
  }
  return 0;
}
// 4328a0 returns the index in the compact array (not the native slot).
int tri_index(EE *e, s16 unit) {
  s16 slots[21];
  int count = weapon_slots(e, unit, slots);
  for (int i = 0; i < count; i++)
    if (B(weapon_record(e, unit, slots[i]) + 26) & 4)
      return i;
  return -1;
}
// 40ee90/40eec0
static int tri_member(EE *e, u32 member) {
  return H(member) != 0xffff && H(member + 4) != 0xffff &&
         tri_index(e, (s16)H(member)) != -1;
}
// 432b40
static int restriction(EE *e, u32 w) {
  if (!w || B(w + 36))
    return 0;
  int mode = (B(w + 33) >> 3) & 15;
  return mode == 1 ? 15 : mode == 2 ? 16 : 0;
}
// 435ec0. s1 initially holds the team; by 435fc4 the compiler has
// repurposed it as a reason byte. The two team pointers remain on stack.
int viewer_list(EE *e, u32 unit_pair, u8 side, u8 member, s16 *slots,
                s8 *reasons, int special) {
  u32 team = W(ViewerPtr) + 660 + 304 * side;
  static const u8 offsets[] = {8, 44, 80, 116, 152, 8, 188};
  u32 pilot = W(team + (member <= 6 ? offsets[member] : 8) + 4);
  s16 available[21], unit = (s16)unit_pair;
  int count = weapon_slots(e, unit, available), m = 0, keys[24];
  for (int i = 0; i < count; i++) {
    int slot = available[i], reason = 0;
    u32 w = weapon_record(e, unit, slot);
    u8 flags = B(w + 26);
    if (member) {
      if (flags & 0x16)
        reason = 1;
    } else if ((flags & 4) && (!B(GP(29660)) || !tri_member(e, team + 44) ||
                               !tri_member(e, team + 80)))
      reason = 4;
    if (!reason && (flags & 16) &&
        !(u8)e->invoke(0x433310, unit_pair, side, member, slot, 0, 0))
      reason = 5;
    int mode = restriction(e, w);
    if (!reason && mode && !(u8)CALL(0x432bb0, mode, pilot, 0))
      reason = 3;
    if (reason && !B(GP(29660)))
      continue;
    slots[m] = slot;
    reasons[m] = reason;
    keys[m++] = -(int)H(w + 10);
  }
  if (!member && special == 1) {
    for (u32 a = 0x4a09e8; H(a) != 0xffff; a += 2) {
      slots[m] = (s16)H(a);
      reasons[m] = 0;
      keys[m] = -10000 - slots[m];
      m++;
    }
  }
  // 3da750 sorts an index permutation by descending key. Stable equivalent.
  for (int i = 1; i < m; i++) {
    for (int j = i; j > 0 && keys[j - 1] < keys[j]; j--) {
      int k = keys[j];
      keys[j] = keys[j - 1];
      keys[j - 1] = k;
      s16 s = slots[j];
      slots[j] = slots[j - 1];
      slots[j - 1] = s;
      s8 r = reasons[j];
      reasons[j] = reasons[j - 1];
      reasons[j - 1] = r;
    }
  }
  return m;
}
// 410260..410854 partial decompilation. Stop at a continuation PC, *not*
// at a successful confirmation. Preserve the engine's error-byte writes.
typedef struct {
  u8 count[2], order[2][2], index[2][2];
  u32 request, side[2];
  u8 flags;
} Plan;
static u32 reject(EE *e, u8 row, u8 side, int detail) {
  B(0x7633e0) = row;
  B(0x7633e1) = side;
  if (detail >= 0)
    B(0x7633e3) = detail;
  return 0x4114a0;
}
u32 prepare_leaders(EE *e, u32 config, u32 dst, Plan *plan) {
  int attack = (B(config + 152) >> 1) & 1;
  if (!dst)
    dst = config + 318;
  plan->request = dst;
  CALL(0x4138f0, dst, 0, 0);
  CALL(0x413b30, 0, 0, 0);
  CALL(0x410080, config, 0, 0);
  CALL(0x40f810, config, 0, 0);
  for (int i = 0; i < 2; i++) {
    int which = attack ^ i;
    u32 side = config + (which ? 0 : 76), team = config + 660 + 304 * which,
        base = dst + 4 + 54 * i;
    plan->side[i] = side;
    plan->count[i] = 0;
    if (!CALL(0x413e90, base, side + 8, 0))
      return reject(e, 0, i + 2, -1);
    for (int pass = i; pass < 2; pass++)
      for (int j = 0; j < 2; j++) {
        u8 bits = B(team + 300 + j);
        if (!pass ? !(bits & 8) : ((!i && (bits & 8)) || !(bits & 16)))
          continue;
        int pos = plan->count[i];
        u32 src = side + 20 + 12 * j;
        if (!CALL(0x413e90, base + 18 * (pos + 1), src, 0))
          return reject(e, j + 1, i + 2, -1);
        if (pass && (bits & 1) && tri_index(e, (s16)H(src)) == -1)
          return reject(e, j + 1, i + 2, 6);
        plan->order[i][pos] = j;
        plan->index[i][j] = pos;
        plan->count[i]++;
      }
  }
  u32 side = plan->side[0];
  s8 slot = B(side + 68);
  if (!pack_order(e, dst + 274, slot, side)) {
    B(0x7633e2) = 4;
    return reject(e, 0, 2, 4);
  }
  plan->flags = attack_flags(e, H(side + 8), slot);
  if (!(u8)CALL(0x434270, attack, 0, 0)) {
    B(0x7633e2) = 4;
    return reject(e, 0, 2, 7);
  }
  if (!(plan->flags & 4))
    return 0x410858;
  wr16(e, dst, H(dst) | 1);
  if (plan->count[0] != 2)
    return reject(e, 8, 2, -1);
  for (int i = 0; i < plan->count[1]; i++)
    pack_order(e, dst + 280 + 6 * i, slot, side + 1 + plan->order[1][i]);
  return 0x411000;
}
