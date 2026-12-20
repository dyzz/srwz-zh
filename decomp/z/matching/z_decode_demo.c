#include "ak.h"

/* 002E3410 */
void decode_demo(Demo *demo, Context *c) {
  u8 *ptr = (u8 *)(demo + 1);
  int i, j, k;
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
    t->color = team->color;
    t->count = 1;
    ptr += sizeof(*team);
    for (j = 0; j < 8; j++) {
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
  /* Each action has one source. Byte 6 gives the number of targets.
   * The selected weapon is stored as a full word. */
  for (i = 0; i < c->action_count; i++) {
    DemoAction *data = (DemoAction *)ptr;
    const DemoMode *mode = &demo_modes[data->mode];
    HitInfo *h;
    const DemoHit *desc;
    a = &c->actions[i];
    a->selected = 0;
    a->skip = 0;
    a->count = 1;
    a->targets = data->targets;
    a->side = c->side ^ mode->side;
    a->split = 0;
    a->triple = 0;
    a->wide = 0;
    a->paired = data->targets >= 2;
    a->intro = 0;
    a->charged_member = -1;
    a->charge = 0;
    a->sources[0].mode = 0;
    *(u32 *)&a->sources[0].state = data->weapon;
    a->sources[0].member = 0;
    h = &a->hits[0];
    h->member = 0;
    desc = &demo_hits[data->types[0]];
    h->form = desc->form;
    h->extra = desc->extra;
    h->special = desc->special;
    h->flag = desc->flag;
    h->reaction = data->reactions[0];
    h->amount = data->damage;
    h->mark = data->mark;
    h->state = data->state;
    ((u8 *)&h->id)[0] = (data->flags & 1) != 0;
    ((u8 *)&h->id)[1] = data->bank;
    h->kind = (data->flags & 2) != 0;
    h->variant = (data->flags & 4) != 0;
    ((u8 *)&h->bank)[1] = 1;
    h->alternate = 0;
    h->show = 0;
    for (j = 1; j < a->targets; j++) {
      HitInfo *h = &a->hits[j];
      const DemoHit *desc;
      h->member = j;
      desc = &demo_hits[data->types[j]];
      h->form = desc->form;
      h->extra = desc->extra;
      h->special = desc->special;
      h->flag = desc->flag;
      h->reaction = data->reactions[j];
      h->mark = 0;
      h->state = 0;
      ((u8 *)&h->id)[0] = 0;
      ((u8 *)&h->id)[1] = 0;
      h->kind = 0;
      h->alternate = 0;
      h->show = 0;
    }
    ptr += sizeof(*data);
  }
}

/* 0042A7A0. Only the side is read here. */
DemoMode demo_modes[7] = {{0, 0, {0}}, {1, 1, {0}}, {0, 2, {0}}, {0, 3, {0}},
                          {0, 0, {0}}, {1, 0, {0}}, {0, 1, {0}}};
