/* Reuse the byte-matched mainline code on the host. EE pointers are never
 * dereferenced. A draw probe records only calls to enqueue the fade surface. */
#include "z_playback.c"
#include "z_mode.c"
#include "battle/fade.c"
#include <stdlib.h>
#include <string.h>

_Static_assert(sizeof(Playback) == 8 && sizeof(PadPair) == 4, "control size");
_Static_assert(AK_OFFSET(Node, elapsed) - AK_OFFSET(Node, color) == 22,
               "clock fields");
_Static_assert(AK_OFFSET(Context, extra) - AK_OFFSET(Context, side) == 9,
               "mode fields");

Renderer renderer;
Playback playback;
PadPair battle_keys;
volatile float scratch_fraction;
u16 draw_x[1], draw_y[1];
char fade_source[1], fade_error[1];
static int alpha;
static Node node;

void draw_node(Renderer *r, Transform *t, void *p) {
  if (r != &renderer || t != &node.transform || p != node.surface || alpha != -1)
    abort();
  alpha = node.surface[23];
}

void init_surface(void *p) { abort(); }
void script_error(const char *why, ...) { abort(); }
void draw_text_run(const char *text, int a, int b, int c) { abort(); }
void mark_text_dirty(void) { abort(); }
int draw_end(int frame, int flag) { abort(); }

void replay_mode(u8 *output, u8 mode, u8 sequence, u8 index, u8 extra) {
  Context c = {0};
  select_animation_mode(&c, mode, sequence, index, extra);
  memcpy(output, &c.sequence_mode, 9);
}

void replay_reset(u8 *output, u8 special) {
  reset_playback(&playback, special);
  memcpy(output, &playback, sizeof(playback));
}

void replay_input(u8 *output, const u8 *before, const u8 *pad) {
  memcpy(&playback, before, sizeof(playback));
  memcpy(&battle_keys, pad, sizeof(battle_keys));
  read_playback(&playback);
  memcpy(output, &playback, sizeof(playback));
}

static void export_fade(u8 *out) {
  out[0] = node.state;
  memcpy(out + 1, (u8 *)&node + AK_OFFSET(Node, color), 24);
}

void replay_tween(u8 *out, float from, float to, u16 duration) {
  tween_opacity(&node, from, to, duration);
  export_fade(out);
}

int replay_fade(u8 *out, const u8 *clock, const u8 *input) {
  node.state = clock[0];
  memcpy((u8 *)&node + AK_OFFSET(Node, color), clock + 1, 24);
  memcpy(&playback, input, sizeof(playback));
  alpha = -1;
  tick_fade(&node);
  export_fade(out);
  return alpha;
}
