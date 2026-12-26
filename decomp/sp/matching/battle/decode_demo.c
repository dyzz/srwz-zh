#include "ak.h"

/* 002E9170 */
void decode_demo(Demo *demo, Context *c) {
  u8 *ptr = (u8 *)(demo + 1);
  int i, j;
  ActionInfo *a;
  c->side = demo->side;
  c->action_count = demo->actions;
  c->extra = demo->extra;
  /* Each team always has eight member records. Their pilot lists are variable.
   */
  for (i = 0; i < 2; i++) {
    TeamInfo *t = &c->teams[i];
    DemoTeam *team = (DemoTeam *)ptr;
    t->background = team->background;
    t->flags = team->flags;
    t->key = team->key;
    t->color = 16;
    t->count = team->count;
    ptr += sizeof(*team);
    for (j = 0; j < 8; j++) {
      int k;
      DemoMember *d = (DemoMember *)ptr;
      ActorInfo *m = &t->members[j];

      m->unit_id = d->unit_id;
      m->pilot_count = d->pilots;
      m->profile.max_hp = m->profile.hp = d->hp;
      m->profile.max_en = m->profile.en = d->en;
      m->states = 0;
      m->other = 0;
      ptr += sizeof(*d);
      for (k = 0; k < d->pilots; k++) {
        DemoPilot *p = (DemoPilot *)ptr;
        Pilot *ref = &m->profile.pilots[k];
        ref->face = p->face;
        ref->data = p->text;
        ref->flag = 0;
        ptr += sizeof(*p);
      }
    }
  }
  /* Actions follow both teams. The selected weapon is stored as a full word. */
  for (i = 0; i < c->action_count; i++) {
    DemoAction *data = (DemoAction *)ptr;
    const DemoMode *mode = &demo_modes[data->mode];
    TeamInfo *target;
    a = &c->actions[i];
    if (data->mode == 5)
      a->intro = 1;
    else
      a->intro = 0;
    a->mode = mode->mode;
    a->side = c->side ^ mode->side;
    a->layers = 0;
    a->charged_member = -1;
    a->selected = 0;
    a->skip = 0;
    a->count = 1;
    a->targets = 1;
    a->split = 0;
    a->triple = 0;
    a->wide = 0;
    a->paired = 0;
    if ((u8)((data->flags & 16) != 0)) {
      a->wide = 1;
      a->count = data->sources;
    } else if ((u8)((data->flags & 32) != 0)) {
      a->triple = 1;
      a->count = data->sources;
    } else
      a->count = 1;
    a->selected = data->selected;
    for (j = 0; j < data->sources; j++) {
      AttackInfo *p = &a->sources[j];
      if (a->selected == j) {
        if (data->mode == 2)
          p->member = 3;
        else
          p->member = 0;
        *(u32 *)&p->state = data->weapon;
        p->mode = 0;
      } else {
        if (j)
          p->member = j + 3;
        else
          p->member = a->selected + 3;
      }
    }
    target = &c->teams[(u8)!a->side];
    if ((u8)((data->flags & 64) != 0)) {
      a->targets = target->count;
      a->skip = 0;
      a->paired = 1;
      decode_hit(demo, a, data, 0);
      for (j = 1; j < a->targets; j++)
        decode_extra_hit(demo, a, data, j);
    } else if ((u8)((data->flags & 32) != 0)) {
      a->targets = target->count;
      a->skip = 0;
      decode_hit(demo, a, data, 0);
      for (j = 1; j < a->targets; j++)
        decode_extra_hit(demo, a, data, j);
    } else if ((u8)((data->flags & 8) != 0)) {
      a->targets = 2;
      a->skip = 1;
      decode_extra_hit(demo, a, data, 0);
      decode_hit(demo, a, data, 1);
    } else {
      a->targets = 1;
      a->skip = 0;
      decode_hit(demo, a, data, 0);
    }
    ptr += sizeof(*data);
  }
}

/* 00487610. Each entry controls which side acts and the action mode. */
DemoMode demo_modes[7] = {{0, 0, {0}}, {1, 1, {0}}, {0, 2, {0}}, {0, 3, {0}},
                          {0, 0, {0}}, {1, 0, {0}}, {0, 1, {0}}};
