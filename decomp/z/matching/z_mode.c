#include "ak.h"

/* 002E6F90 */
void select_animation_mode(Context *c, u8 mode, u8 seq, u8 index, u8 extra) {
  const AnimationMode *m = &animation_modes[mode];
  c->show_bands = m->show_bands;
  c->show_portrait = m->show_portrait;
  c->show_targets = m->show_targets;
  c->cue_a = m->cue_a;
  c->show_panel = m->show_panel;
  c->alternate = m->alternate;
  c->sequence_mode = seq;
  c->cue_b = index;
  c->extra = extra;
}

/* 0043FE20. Mode 6 alone selects the alternate playback path. */
const AnimationMode animation_modes[7] = {
    {1, 1, 1, 1, 0, 1, 0, {0}}, {1, 1, 0, 1, 0, 1, 0, {0}},
    {1, 1, 1, 0, 0, 1, 0, {0}}, {1, 1, 0, 0, 0, 1, 0, {0}},
    {0, 0, 0, 0, 0, 0, 0, {0}}, {1, 1, 1, 1, 0, 1, 1, {0}},
    {1, 1, 0, 1, 1, 1, 0, {0}}};
