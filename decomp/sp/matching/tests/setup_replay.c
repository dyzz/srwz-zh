/* Wasm32 keeps the 32-bit EE pointers and record offsets. Non-animation
 * services are supplied from observed call/return pairs. */
/* Bind EE addresses after declarations and before compiling the bodies. */
// clang-format off
#include "map_setup.h"
#include "setup_addresses.h"
#include "map_setup.c"
#include "init_members.c"
#include "init_battle_info.c"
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
