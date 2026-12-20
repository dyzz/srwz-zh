#include "ak.h"

/* 002ECED0 */
void select_animation_mode(Context *c, u8 mode, u8 seq, u8 cue, u8 index,
                           u8 extra) {
  c->recompute = animation_modes[mode].recompute;
  c->show_targets = animation_modes[mode].show_targets;
  c->show_gate = animation_modes[mode].show_gate;
  c->show_panel = animation_modes[mode].show_panel;
  c->show_bands = animation_modes[mode].show_bands;
  c->pad1 = animation_modes[mode].pad1;
  c->show_portrait = animation_modes[mode].show_portrait;
  c->pad2 = animation_modes[mode].pad2;
  c->enabled = animation_modes[mode].enabled;
  c->cue_d = animation_modes[mode].cue_d;
  c->force_color = animation_modes[mode].force_color;

  c->cue_a = cue;
  switch (mode) {
  case 3:
    c->alternate = 1;
    c->show_alt = 1;
    break;
  case 4:
    c->alternate = 1;
    c->show_alt = 0;
    break;
  default:
    c->alternate = 0;
    break;
  }
  c->sequence_mode = seq;
  c->cue_b = index;
  c->extra = extra;
}

/* 004B3C20. The first eleven bytes are copied to context +4272.
 * Modes 3 and 4 decode OP and ST records instead of using prebuilt actions. */
const AnimationMode animation_modes[5] = {
    {0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, {0}},
    {1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, {0}},
    {1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, {0}},
    {0, 0, 0, 1, 1, 1, 1, 1, 1, 2, 1, {0}},
    {0, 0, 0, 1, 1, 1, 1, 1, 1, 2, 1, {0}}};
