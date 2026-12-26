#ifndef SRWZ_MENU_H
#define SRWZ_MENU_H
#include "sp.h"
/* EE object prefix. A callback at +64 can consume the action and leave
 * the old item focused. The rest of the widget is outside this view. */
typedef struct Focus {
  u8 active, other;
  u16 id;
  u8 reserved[60];
  int (*on_focus)(void);
} Focus;
typedef int (*MenuHandler)(int);
extern MenuHandler menu_handlers[16];
extern u8 transition_state, background_changed, overlay_changed;
extern void clear_text_origin(void), mask_viewer_input(void),
    prepare_viewer_frame(void);
extern int draw_background(int, int), draw_panels(int);
extern void reset_focus(void), release_input(void), clear_hint(void);
extern int finish_viewer_frame(int);
extern void mark_menu_dirty(void), mark_text_dirty(void),
    reset_text_style(void);
typedef struct {
  u32 data[64];
} Block256;
typedef struct {
  u32 data[8];
} Words8;
typedef struct {
  u8 data[32];
} Bytes32;
typedef struct {
  s8 data[6];
} Bytes6;
typedef struct {
  u16 data[11];
} Halfs11;
typedef struct {
  s8 data[11];
} Bytes11;
typedef struct {
  s8 data[17];
} Bytes17;
typedef struct {
  Block256 base;
  Words8 words;
  Bytes32 keys;
  Bytes6 left, right;
  Halfs11 ids;
  Bytes11 flags;
  Bytes17 remaining;
} Frame;
extern Frame view_frame;
extern Frame frame_default;
extern Frame *viewer_input;
extern u8 normal_viewer;
extern void emit_hint(int, int, int), pair_hints(int, int), push_hint(int);
extern void set_background(int);
#define STEP viewer_state.step
#define SIDE viewer_state.side
#define SUB viewer_state.sub
#define POS viewer_state.pos
#define RAW_POS (*(u8 *)&viewer_state.pos)
#define RAW_MODE (*(u8 *)&viewer_state.mode)
#define DEPTH viewer_state.depth
#define SAVED_UNIT viewer_state.saved
#define UNITS viewer_state.unit_copy
#define PILOTS viewer_state.pilot_copy
static inline void copy_settings(Snapshot *dst, const Snapshot *src) {
  dst->side[0] = src->side[0];
  dst->side[1] = src->side[1];
  dst->opts = src->opts;
}
extern void open_units(u8, s8, Unit, int);
extern int set_partner(void *, s8, s8, Unit);
extern void accept_selection(void);
extern int tick_units(void *);
extern Unit selected_unit(void);
Unit current_unit(void), current_pilot(void),
    viewer_pilot(Settings *, s8, s8, s8);
s16 current_slot(void);
void choose_unit(Unit), choose_pilot(Unit, s8), choose_slot(s16),
    remember_unit(void);
void set_position(s8, s8), swap_units(int), swap_pilots(s8, s8);
int needs_weapon(void), different_unit(Unit, Unit);
extern int set_unit(void *, s8, s8, Unit), set_slot(void *, s8, s8, s16);
extern void set_pilot(void *, s8, s8, Unit, s8);
static inline void save_units(void) {
  if (!viewer_state.units_saved) {
    copy_settings(&UNITS, (Snapshot *)config);
    viewer_state.units_saved = 1;
  }
}
static inline void finish_choice(void) {
  accept_selection();
  sound(19);
  reset(1);
}
int settings_handler(int cursor);
int options_handler(int cursor);
int load_handler(int cursor);
int save_handler(int cursor);
int audio_options_handler(int cursor);
int music_handler(int cursor);
int partner_handler(int cursor);
int unit_handler(int cursor);
int pilot_handler(int cursor);
int weapon_handler(int cursor);
int mode_handler(int cursor);
int formation_handler(int cursor);
int actions_handler(int cursor);
int team_handler(int cursor);
int viewer_tick(int cursor);
int viewer_transition(void);
u8 attack_flags(s16, s16);
int weapon_option(s16, s16);
extern void rebuild_teams(void *);
int set_track(void *, s16), set_team(void *, s8, s16);
void set_formation(void *, s8, s8);
extern int cycle_slot(u8, s8, int);
typedef struct {
  u8 value;
} ActionValue;
extern void set_action(void *, s8, s8, ActionValue);
extern u8 diagnosis[4];
static inline int can_undo(Settings *cfg) { return cfg->history_pos > 0; }
static inline int can_redo(Settings *cfg) {
  return cfg->history_pos < cfg->history_count;
}
extern int default_slot(Unit, Unit, s8);
extern Unit default_pilot(Unit);
static inline SideCopy *side_choices(void *cfg, s8 side) {
  /* Logical side 1 occupies the first 76 bytes. Team[] uses the logical index.
   */
  return side ? (SideCopy *)cfg : (SideCopy *)cfg + 1;
}
static inline void clear_choice(MemberChoice *v) {
  v->key.id.unit = -1;
  v->key.id.variant = -1;
  v->pilots.units[0].id.unit = -1;
  v->pilots.units[0].id.variant = -1;
  v->pilots.units[1].id.unit = -1;
  v->pilots.units[1].id.variant = -1;
}
extern void choose_theme(void *, s8, int);
extern int pilot_capacity(Unit);
#endif
