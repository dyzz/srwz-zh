/* Drive the actual phase functions with a simulated file request, input and
 * three possible world results. No synthetic case is counted as EE coverage. */
#include "ak.h"
#include "demo_files_io.c"
#include "open_animation.c"
#include "phase_play.c"
#include "phase_wait.c"
#include "select_animation_mode.c"
#include <assert.h>
#include <string.h>

int (*phase)(void);
int demo_cursor, last_demo_sound;
Files demo_files;
CueWindow text_window;
static Context input;
Context *context = &input;
Playback playback;
Renderer renderer;
Battle active_battle;
Store *world_store;
static Store store;
static int pending, file_id, textures;
static u32 block[64];
static int offsets[5] = {0, 16, 64, 80, 192};
static int result, calls;

void *alloc_object(unsigned size) {
  assert(size == sizeof(Store));
  return &store;
}
Store *init_store(Store *s) {
  assert(s == &store);
  return s;
}
void bind_animation(Renderer *r, Context *c, int first) {
  assert(r == &renderer && c == context && first == 12224);
}
void release_cues(void) {}
void request_data(int file, int start, int len, void *ref, void *buffer) {
  assert(start == 64 && len == 128 && ref == &demo_files && buffer == 0);
  file_id = file;
  demo_files.base = (u8 *)block;
  block[1] = 16;
}
int loading(void) { return pending; }
void bind_texture(Renderer *r, int bank, int slot, void *ptr) {
  assert(r == &renderer && bank == 18 && !slot && ptr == block + 8);
  textures++;
}
int phase_prepare(void) {
  assert(0);
  return 0;
}
void read_playback(Playback *p) {
  assert(p == &playback && !text_window.column && !text_window.row);
  calls = 1;
}
u16 battle_tick(Battle *b) {
  assert(calls == 1 && b == &active_battle && text_window.active);
  calls = 12;
  return result;
}
void destroy_world(Battle *b) {
  assert(b == &active_battle);
  calls = 10 * calls + 3;
}
void close_animation(Renderer *r) {
  assert(r == &renderer);
  calls = 10 * calls + 4;
}
void end_cue(void) { calls = 10 * calls + 5; }
void stop_cues(void) { calls = 10 * calls + 6; }
void reset_data(void *ptr) {
  assert(ptr == &demo_files);
  calls = 10 * calls + 7;
}
void stop_demo_sound(void) { calls = 10 * calls + 8; }

static void enter(int mode) {
  textures = file_id = 0;
  context->demos[0].offsets = context->demos[1].offsets = offsets;
  context->demos[0].id = 3;
  context->demos[1].id = 4;
  context->show_alt = 5;
  select_animation_mode(context, mode, 3, 7, 1, 9);
  assert(context->sequence_mode == 3 && context->cue_a == 7 &&
         context->cue_b == 1 && context->extra == 9);
  assert(context->show_alt == (mode == 3 ? 1 : mode == 4 ? 0 : 5));
  assert(context->recompute == (mode == 1 || mode == 2));
  assert(context->show_targets == context->recompute &&
         context->show_gate == context->recompute);
  assert(context->show_bands == (mode != 0) &&
         context->show_portrait == (mode != 0));
  open_animation(context, 12224);
  assert(last_demo_sound == -1 && world_store == &store);
  if (mode >= 3) {
    assert(file_id == mode && demo_cursor == 0 && phase == phase_wait);
    pending = 1;
    assert(phase() == 0 && phase == phase_wait && !textures);
    pending = 0;
    assert(phase() == 0 && demo_files.data == (u8 *)(block + 4));
    assert(textures == (mode == 3));
  } else
    assert(!file_id);
  assert(phase == phase_prepare);
}

static int play(int code, int cursor, int delta) {
  demo_cursor = cursor;
  playback.delta = delta;
  phase = phase_play;
  result = code;
  text_window.column = text_window.row = 6;
  text_window.active = 0;
  return phase();
}

int main(void) {
  DemoTable list = {7};
  for (int mode = 0; mode <= 4; mode++) {
    enter(mode);
    assert(play(0, 2, 1) == 0 && calls == 12 && phase == phase_play);
    assert(play(2, 2, 1) == 1 && calls == 123478);
    if (mode < 3) {
      assert(play(1, 2, 1) == 1 && calls == 123456);
      continue;
    }
    demo_files.data = (u8 *)&list;
    for (int i = 0; i < 7; i++)
      for (int delta = -128; delta < 128; delta++) {
        int next = i + delta;
        int end = delta >= -1 && delta <= 1 && (next < 0 || next >= 7);
        assert(play(1, i, delta) == (end ? 2 : 0));
        if (end)
          assert(calls == 123478 && demo_cursor == next);
        else {
          assert(phase == phase_prepare && calls == 1234);
          assert(demo_cursor == (next < 0 ? 0 : next > 6 ? 6 : next));
        }
      }
  }
  return 0;
}
