#include "ak.h"

/* 002ECD40 */
void load_animation_files(Context *c) {
  c->bundles.offsets = load_index(srvc_seg, 1);
  c->bundles.id = animation_file_id(srvc_bin);
  c->assets[0].offsets = load_index(twp_seg, 1);
  c->backgrounds.offsets = load_index(tbg_seg, 1);
  c->units.offsets = load_index(trb_seg, 1);
  c->cutins[0].offsets = load_index(tci_seg, 1);
  c->assets[1].offsets = load_index(tba_seg, 1);
  c->cutins[1].offsets = load_index(tici_seg, 1);
  c->offsets = load_index(tricmn_seg, 1);
#ifndef SRWZ_MAINLINE
  c->demos[0].offsets = load_index(op_seg, 1);
  c->demos[1].offsets = load_index(st_seg, 1);
#endif
  c->assets[0].id = animation_file_id(twp_bin);
  c->backgrounds.id = animation_file_id(tbg_bin);
  c->units.id = animation_file_id(trb_bin);
  c->cutins[0].id = animation_file_id(tci_bin);
  c->assets[1].id = animation_file_id(tba_bin);
  c->cutins[1].id = animation_file_id(tici_bin);
  c->id = animation_file_id(tricmn_bin);
#ifndef SRWZ_MAINLINE
  c->demos[0].id = animation_file_id(op_bin);
  c->demos[1].id = animation_file_id(st_bin);
#endif
}
