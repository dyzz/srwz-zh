#include "ak.h"

/* 002F21E0 */
void set_cue(Cue *cue, u8 v) { cue->state = v; }

/* 002F21F0 */
void cue_params(u8 a, u8 b, u8 c, u8 d) {
  cue_a = a;
  cue_b = b;
  cue_c = c;
  cue_d = d;
}

/* 002F2210 */
void release_cues(void) {
  int i;
  stop_cues();
  for (i = 0; i < 2; i++)
    set_cue(&cues[i], 0);
}

/* 002F2260 */
u8 cues_busy(void) { return any_cue(cues); }

/* 002F2270 */
u8 cue_by_id(int id) { return matching_cue(cues, (u8)id); }

/* 002F2280 */
u8 *queue_op(Program *p, u16 code, u16 bytes) {
  Op *op = &p->op[p->count];
  op->code = code;
  if (bytes) {
    u8 units = bytes >> 3;
    op->args = p->arena + p->used * 8;
    p->used += units;
  } else
    op->args = 0;
  p->count++;
  return op->args;
}
