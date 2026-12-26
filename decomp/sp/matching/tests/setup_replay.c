/* Wasm32 keeps the 32-bit EE pointers and record offsets. Non-animation
 * services are supplied from observed call/return pairs. */
/* Bind EE addresses after declarations and before compiling the bodies. */
// clang-format off
#include "map_setup.h"
#include "setup_addresses.h"
#include "map_setup.c"
#include "init_members.c"
#include "init_battle_info.c"
#ifdef TEST_WEAPON_CHOICES
#include "link_slot.c"
#include "choose_form.c"
#include "list_variants.c"
#endif
// clang-format on
#ifdef SRWZ_MAINLINE
#include "z_mode.c"
#else
#include "select_animation_mode.c"
#endif

/* The JS harness loads only the captured EE ranges, above the wasm stack.
 * Operations on the animation context still use the original C functions. */
void begin(unsigned int e, unsigned int r) {
  begin_battle_setup((Encounter *)e, (Resolutions *)r);
}
void prepare(void) { prepare_animation(); }

/* Run add_member separately with a dense input crew. Its other services
 * have simple test doubles only for this exhaustive table check. */
const s16 *group_rows(void) { return (const s16 *)pilot_groups; }
static MapUnit sample;
static UnitIdentity model;
static MapPilot crew[6];
static PilotEntry entries[6];

ActorInfo *crew_case(int leader, int a, int b, int c, int d, int e) {
  int ids[6] = {leader, a, b, c, d, e};
  int i;
  first_side = 0;
  setup_output = &map_animation;
  side_count[0] = side_count[1] = 0;
  sample.hp = sample.max_hp = 1;
  sample.model = &model;
  for (i = 0; i < 6; i++) {
    entries[i].id = ids[i];
    crew[i].entry = &entries[i];
    sample.pilots[i] = ids[i] < 0 ? 0 : &crew[i];
  }
  add_member(0, &sample, 0);
  return &setup_output->teams[0].members[0];
}

#ifdef TEST_WEAPON_CHOICES
const LinkEntry *choice_rows(void) { return &link_entries[0][0]; }

/* Two occupied slots with configurable classes in an otherwise empty list.
 * Return both result channels so early exits must preserve the alternate. */
int weapon_case(int x, int kind_x, int y, int kind_y) {
  static WeaponBits info[21];
  int i, chosen, alternate = 22;
  for (i = 0; i < 21; i++) {
    int k = i == x ? kind_x : i == y ? kind_y : 0;
    sample.weapons[i].info = &info[i];
    info[i].active = k != 0;
    info[i].preferred = k == 4;
    info[i].one = k == 3;
    info[i].group = k == 1;
  }
  chosen = choose_form(&sample, &alternate);
  return (alternate << 8) | (chosen + 1);
}

/* The JS side verifies all six parameters, including the selected pointer. */
unsigned int *variant_case(int j) {
  static Squad s, t;
  static MapUnit units[3];
  static s16 ids[21], count;
  static FlagPair bits[21];
  static unsigned int args[6];
  for (int i = 0; i < 3; i++)
    s.members[i] = &units[i];
  list_variants(&s, j, &t, ids, &count, bits);
  args[0] = (unsigned int)&s;
  args[1] = (unsigned int)&units[j];
  args[2] = (unsigned int)&t;
  args[3] = (unsigned int)&ids[0];
  args[4] = (unsigned int)&count;
  args[5] = (unsigned int)&bits[0];
  return args;
}
#endif
