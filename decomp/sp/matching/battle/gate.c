#include "ak.h"

/* 002EE690 */
void init_gate(Gate *g) {
  init_gate_icon(g->icons, 16);
  init_gate_icon(&g->icons[1], 16);
  g->widget.ticks[1] = 10;
  g->widget.ticks[2] = 40;
  g->widget.ticks[3] = 10;
  g->widget.time = 0;
  g->widget.state = 0;
}

/* 002EE6F0 */
void start_gate(Gate *g, int index) {
  const GateIcon *p;
  g->widget.time = 0;
  g->widget.state = 1;
  g->index = index;
  p = &gate_icons[index];
  g->icons[0].image.du = p->x;
  g->icons[0].image.dv = p->y;
  g->icons[0].image.u = p->width;
  g->icons[1].image.du = p->x2;
  g->icons[1].image.dv = p->y2;
  g->icons[1].image.u = p->width2;
}

/* 004B3CD0 */
const GateIcon gate_icons[10] = {
    {0, 0, 152, 0, 0, 0},          {152, 0, 216, 0, 0, 0},
    {0, 40, 152, 0, 0, 0},         {152, 40, 152, 0, 80, 112},
    {152, 40, 152, 0, 120, 112},   {152, 40, 152, 0, 160, 112},
    {152, 40, 152, 224, 80, 112},  {152, 40, 152, 112, 80, 112},
    {152, 40, 152, 112, 120, 112}, {152, 40, 152, 112, 160, 112}};
