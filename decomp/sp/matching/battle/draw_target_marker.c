#include "ak.h"

/* 002EC750 */
void draw_target_marker(TargetPanel *p, Transform *parent, u8 index,
                        float scale) {
  p->icon.image.cy = (s16)notice_offsets[index].y + 8;
  draw_node(&renderer, parent, &p->icon);
}
