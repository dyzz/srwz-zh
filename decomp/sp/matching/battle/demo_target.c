#include "ak.h"

/* 002E9010 */
void decode_hit(Demo *demo, ActionInfo *a, DemoAction *data, int index) {
  HitInfo *h = &a->hits[index];
  const DemoHit *desc;
  h->member = index;
  desc = &demo_hits[data->types[index]];
  h->form = desc->form;
  h->extra = desc->extra;
  h->special = desc->special;
  h->flag = desc->flag;
  h->reaction = data->reactions[index];
  h->amount = data->damage;
  h->mark = data->mark;
  h->state = data->state;
  ((u8 *)&h->id)[0] = (data->flags & 1) != 0;
  ((u8 *)&h->id)[1] = data->bank;
  h->kind = (data->flags & 2) != 0;
  if ((u8)((data->flags & 16) != 0)) {
    h->variant = 1;
    ((u8 *)&h->bank)[1] = 1;
  } else if ((u8)((data->flags & 4) != 0)) {
    h->variant = 1;
    ((u8 *)&h->bank)[1] = 0;
  } else
    h->variant = 0;
  h->alternate = 0;
  h->show = 0;
}

/* 002E9100 */
void decode_extra_hit(Demo *demo, ActionInfo *a, DemoAction *data, int index) {
  HitInfo *h = &a->hits[index];
  const DemoHit *desc;
  h->member = index;
  desc = &demo_hits[data->types[index]];
  h->form = desc->form;
  h->extra = desc->extra;
  h->special = desc->special;
  h->flag = desc->flag;
  h->reaction = data->reactions[index];
  h->mark = 0;
  h->state = 0;
  ((u8 *)&h->id)[0] = 0;
  ((u8 *)&h->id)[1] = 0;
  h->kind = 0;
  h->alternate = 0;
  h->show = 0;
}

/* 00487680. The four bytes feed HitInfo offsets 17, 25, 5 and 7. */
DemoHit demo_hits[7] = {{0, 0, 0, 0, {0}}, {0, 0, 1, 0, {0}}, {1, 0, 0, 0, {0}},
                        {1, 0, 1, 0, {0}}, {1, 1, 0, 0, {0}}, {2, 0, 0, 0, {0}},
                        {2, 0, 0, 1, {0}}};
