/* What scan_wide_parked.py and push_wide_parked.py of docs/battle-wide-re1 ask. */
#include "wide_bake.c"
#include "wide_check.c"

/* Before a cut-in is baked it has no view note. Measure the drawing
 * in the same view that Baker uses when placing its 16:9 pictures. */
int apart_at(const Inst *inst, int n, float (*out)[8], int max, float *view) {
  check_given = view;
  int count = all_apart(inst, n, out, max);
  check_given = 0;
  return count;
}
