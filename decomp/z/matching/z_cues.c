#include "ak.h"

/* 002EBE50 */
void release_cues(void) {
  stop_cues();
  cues[0].state = 0;
  cues[1].state = 0;
}

/* 002EBE80 */
u8 cues_busy(void) {
  u8 result = 0;
  int i;
  Cue *p;
  for (i = 0, p = cues; i < 2; i++, p++) {
    if (p->state > 0) {
      result = 1;
      break;
    }
  }
  return result;
}

/* 002EBEC0 */
u8 cue_by_id(int id) { return channel_for_layer((u8)id); }

/* 002EBF10 */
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
