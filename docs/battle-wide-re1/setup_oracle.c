/* Host-only boundary for validation and edit replays. External calls forward
 * their arguments to the trace checker. The actual decisions, indexing,
 * fallback and writes run in the files compiled for the EE. */
#include "menu.h"
#include <stddef.h>
#include <stdint.h>
#include <string.h>

_Static_assert(sizeof(Unit) == 4 && sizeof(Weapon) == 40 &&
                   offsetof(Weapon, hidden) == 27 &&
                   sizeof(MemberChoice) == 12 && sizeof(SideCopy) == 76 &&
                   sizeof(Snapshot) == 158 && sizeof(PackedCombo) == 62 &&
                   sizeof(BattleRequest) == 342 &&
                   offsetof(BattleRequest, attack_order) == 274 &&
                   offsetof(BattleRequest, formation) == 328,
               "SP choices and battle request");
_Static_assert(sizeof(Settings) == 3876 && offsetof(Settings, request) == 318 &&
                   offsetof(Settings, team) == 660 && sizeof(Team) == 304 &&
                   offsetof(Team, combo) == 240 &&
                   offsetof(Team, available) == 300 &&
                   offsetof(Settings, history) == 1334 &&
                   offsetof(Settings, history_count) == 3864,
               "SP configuration");

s16 slots[853][21];
Weapon weapons[32768];
u8 request_flag, diagnosis[4];
Settings setup;

typedef int (*Boundary)(unsigned, intptr_t, intptr_t, intptr_t, intptr_t);
static Boundary trace_call;
void set_boundary(Boundary callback) { trace_call = callback; }
int compare_memory(const void *a, const void *b, int n) {
  return memcmp(a, b, n);
}
void clear_request(BattleRequest *out) {
  trace_call(0x4138f0, (intptr_t)out, 0, 0, 0);
}
void prepare_members(void) { trace_call(0x413b30, 0, 0, 0, 0); }
void simplify_setup(void *cfg) { trace_call(0x410080, (intptr_t)cfg, 0, 0, 0); }
void rebuild_teams(void *cfg) { trace_call(0x40f810, (intptr_t)cfg, 0, 0, 0); }
int pack_member(PackedActor *out, MemberChoice *src, u8 flag) {
  return trace_call(0x413e90, (intptr_t)out, (intptr_t)src, flag, 0);
}
int pack_order(PackedOrder *out, s8 slot, u8 *action) {
  return trace_call(0x4142b0, (intptr_t)out, slot, (intptr_t)action, 0);
}
int tri_index(s16 id) { return trace_call(0x4328a0, id, 0, 0, 0); }
int squad_index(s16 id) { return trace_call(0x4327e0, id, 0, 0, 0); }
int slot_selectable(s8 side, s8 pos) {
  return trace_call(0x434270, side, pos, 0, 0);
}
Unit combination_pilot(Combination *combo, int index) {
  Unit result = {{0, 0}};
  trace_call(0x433be0, (intptr_t)&result, (intptr_t)combo, index, 0);
  return result;
}
int select_line(Unit *a, Unit *b, Unit *c, Unit *d) {
  return trace_call(0x4405c0, (intptr_t)a, (intptr_t)b, (intptr_t)c,
                    (intptr_t)d);
}
int team_icon(s16 group) { return trace_call(0x42b650, group, 0, 0, 0); }
int resolve_track(s16 id) { return trace_call(0x3c1540, id, 0, 0, 0); }
int default_slot(Unit unit, Unit pilot, s8 pos) {
  return trace_call(0x432dc0, unit.packed, pilot.packed, pos, 0);
}
