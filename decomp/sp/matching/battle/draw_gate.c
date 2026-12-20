#include "ak.h"

/* 002EE750 */
void draw_gate(Gate *g, Transform *parent, u8 index) {
  if (!g->widget.state)
    return;
  copy_transform(&g->pose, &panel_default);
  g->pose.local.translation.v[0] = -156;
  g->pose.local.translation.v[1] = 12.0f + notice_offsets[index].y;
  combine_matrix(&g->pose, parent);
  draw_node(&renderer, &g->pose, &g->icons[0]);
  if (g->index > 2) {
    g->icons[1].image.cx = g->icons[0].image.cx + g->icons[0].image.u;
    g->icons[1].image.cy = g->icons[0].image.cy;
    draw_node(&renderer, &g->pose, &g->icons[1]);
  }
}
