#include "ak.h"

/* 002FFCA0 */
void bind_node_keys(AnimNode *n, Seq *seq, int index) {
  u8 *data = (u8 *)seq;
  u32 *offset = (u32 *)((index << 2) + (u32)data);
  u8 *base = data + data[0] * 4;
  u32 start = offset[1];
  n->child = 0;
  bind_keys(&n->keys, (KeyHeader *)((start << 2) + (u32)base + 8));
  n->status.all = 0;
}
