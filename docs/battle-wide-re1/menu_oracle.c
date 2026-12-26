/* Host-only boundaries for replaying the matching C, never linked into EE code.
 * Draw results and external predicates come from trace observations. */
#include "menu.h"
#include <stddef.h>
#include <string.h>

_Static_assert(sizeof(Viewer) == 352 && offsetof(Viewer, unit_copy) == 32 &&
                   offsetof(Viewer, pilot_copy) == 192 &&
                   offsetof(Viewer, pilots_saved) == 350,
               "SP viewer state");
_Static_assert(sizeof(Snapshot) == 158 && sizeof(Team) == 304 &&
                   sizeof(Entry) == 36 && offsetof(Settings, team) == 660 &&
                   offsetof(Settings, track) == 1268 &&
                   offsetof(Settings, history_pos) == 3868,
               "SP settings");
_Static_assert(offsetof(Frame, ids) == 332 &&
                   offsetof(Frame, remaining) + 17 == 382,
               "SP input frame");
Viewer viewer_state;
Frame view_frame, frame_default;
static Settings settings;
void *config = &settings, *audio;
u8 transition_state, background_changed, overlay_changed;
int scene, return_scene, saved_scene, saved_return;
u8 launch_state[1];
u16 battle_scene_id;
int phase_audio, phase_done, launch_count, check_error, callback_id;
int rebuild_count, restore_count;
static int events, draw_overlay, panel_result;
static Frame after_draw;
u8 copied[382], prepared[382];

void clear_text_origin(void) { memcpy(copied, &view_frame, sizeof copied); }
void prepare_viewer_frame(void) {
  memcpy(prepared, &view_frame, sizeof prepared);
}
int draw_background(int cursor, int layer) {
  events |= 1;
  return cursor;
}
void reset_focus(void) { events |= 2; }
int draw_panels(int cursor) {
  events |= 4;
  view_frame = after_draw;
  overlay_changed = draw_overlay;
  return panel_result;
}
void release_input(void) { events |= 8; }
void clear_hint(void) { events |= 16; }
int finish_viewer_frame(int cursor) {
  events |= 32;
  return cursor;
}
void mark_menu_dirty(void) { events |= 64; }
void mark_text_dirty(void) { events |= 128; }
void reset_text_style(void) { events |= 256; }

/* Handler 1 runs viewer_confirm from the matching tree. The other handlers are
 * observed at entry here, and their EE effects are checked separately. */
#define PAGE(name, index)                                                      \
  int name(int cursor) {                                                       \
    callback_id = index;                                                       \
    return cursor;                                                             \
  }
PAGE(settings_handler, 0)
PAGE(options_handler, 2)
PAGE(load_handler, 3)
PAGE(save_handler, 4)
PAGE(audio_options_handler, 5)
PAGE(music_handler, 6)
PAGE(partner_handler, 7)
PAGE(unit_handler, 8)
PAGE(pilot_handler, 9)
PAGE(weapon_handler, 10)
PAGE(mode_handler, 11)
PAGE(formation_handler, 12)
PAGE(actions_handler, 13)
PAGE(team_handler, 14)

int validate(void *cfg, void *kind) {
  callback_id = 1;
  return check_error;
}
void restore_config(void *cfg) { restore_count++; }
void rebuild_teams(void *cfg) { rebuild_count++; }
void sync_config(void *cfg) {}
void apply_config(void *cfg) {}
void snapshot(void *cfg) {}
void sound(int n) {}
void stop(void *src) {}
void error_msg(void) {}
void close_options(void) {}
void close_load(void) {}
void close_save(void) {}
void stop_music(void) {}
void close_units(void) {}
void close_pilots(void) {}
void close_weapons(void) {}
void close_mode(void) {}
void close_actions(void) {}

void update_scene(void) {}
void fade_view(int mode, int duration, int layer, int from, int to) {}
int fade_done(void) { return phase_done; }
int audio_busy(void *src) { return phase_audio; }
void prepare_playback(void *request, void *target, int f) {
  if (request == (u8 *)config + 318 && target == launch_state && !f)
    launch_count++;
}

int frame_oracle(int cursor, int panel_cursor, int overlay, const void *drawn) {
  events = 0;
  callback_id = 15;
  draw_overlay = overlay;
  panel_result = panel_cursor;
  memcpy(&after_draw, drawn, 382);
  viewer_tick(cursor);
  return events;
}
void reset_pop(const void *bytes) {
  restore_count = rebuild_count = 0;
  memcpy(&settings.choices, bytes, sizeof(Snapshot));
}
const void *choice_bytes(void) { return &settings.choices; }
