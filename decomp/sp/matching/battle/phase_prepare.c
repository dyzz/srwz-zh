#include "ak.h"

/* 002E9670 */
int phase_prepare(void) {
  int i;
  AssetIndex *db;
  load_bank(0, 2);
  for (i = 0; i < 32; i++)
    AT_INDEX(VramPage, renderer.images.slot, i)->valid = 0;
  for (i = 0; i < 32; i++)
    AT_INDEX(VramPage, renderer.palettes.slot, i)->valid = 0;
  {
    Mark *m = marks;
    for (i = 0; i < 6; i++)
      m[i].id = -1;
  }
  if (context->alternate) {
    Demo *d = (Demo *)(demo_files.data + demo_files.offsets[demo_cursor + 2]);
    if (last_demo_sound != d->sound) {
      play_demo_sound(d->sound, 0, 0, 0, 3, 0);
      last_demo_sound = d->sound;
    }
    decode_demo(d, context);
    init_animation(&renderer);
    build_timeline(&active_battle);
  } else {
    init_animation(&renderer);
    build_timeline(&active_battle);
  }
  while (bank_pending())
    wait_sound(1);
  /* Background, robot and pilot lookups fill the dialogue masks. */
  db = &asset_db;
  load_indices(db);
  {
    int i;
    for (i = 0; i < 2; i++) {
      TeamInfo *t = &context->teams[i];
      int j;
      BackgroundIndex *b = background_index(db, t->background);
      t->traits.group = b->group;
      t->traits.subgroup = b->subgroup;
      t->traits.masks = b->masks;
      for (j = 0; j < 8; j++) {
        ActorInfo *m = &t->members[j];
        int k;
        RobotIndex *r = robot_index(db, m->unit_id);

        if (!r)
          continue;
        m->asset = r->asset;
        m->id = r->id;
        m->traits.group = r->group;
        m->traits.subgroup = r->subgroup;
        m->traits.masks = r->masks;
        for (k = 0; k < 7; k++) {
          Pilot *p = &m->profile.pilots[k];
          PilotIndex *u = pilot_index(db, p->face);
          if (u) {
            p->standard = u->standard;
            p->pad = u->pad;
            p->id = u->id;
            p->split = u->split;
            p->traits.group = u->group;
            p->traits.subgroup = u->subgroup;
            p->traits.masks = u->masks;
          }
        }
      }
    }
  }
  /* Split layers and triples resolve several sources. Other actions look up the
   * selected one. */
  {
    int i;
    for (i = 0; i < context->action_count; i++) {
      ActionInfo *a = &context->actions[i];
      if (a->split) {
        int j;
        for (j = 0; j < a->layers; j++) {
          AttackInfo *p = &a->split_sources[j];
          WeaponIndex *w = weapon_index(
              db, renderer.context->teams[a->side].members[p->member].unit_id,
              p->state);
          p->id = w->id;
          p->bank = w->bank;
          p->variant = w->variant;
          p->show = w->show;
          p->number = w->number;
          p->alternate = w->alternate;
        }
      }
      if (a->triple) {
        int j;
        for (j = 0; j < a->count; j++) {
          AttackInfo *p = &a->sources[j];
          WeaponIndex *w = weapon_index(
              db, renderer.context->teams[a->side].members[p->member].unit_id,
              p->state);
          if (w) {
            p->id = w->id;
            p->bank = w->bank;
            p->variant = w->variant;
            p->show = w->show;
            p->number = w->number;
            p->alternate = w->alternate;
          }
        }
      } else {
        AttackInfo *p = &a->sources[a->selected];
        WeaponIndex *w = weapon_index(
            db, renderer.context->teams[a->side].members[p->member].unit_id,
            p->state);
        if (w) {
          p->id = w->id;
          p->bank = w->bank;
          p->variant = w->variant;
          p->show = w->show;
          p->number = w->number;
          p->alternate = w->alternate;
        }
      }
    }
  }
  release_indices(db);
  start_battle(&active_battle, 0, 0, 0);
  phase = phase_play;
  return 0;
}
