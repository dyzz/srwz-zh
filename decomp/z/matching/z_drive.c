#include "ak.h"

static inline void release_demo(void) {
  if (demo_files.offsets) {
    free_bytes(demo_files.offsets);
    demo_files.offsets = 0;
  }
  if (demo_files.data) {
    free_bytes(demo_files.data);
    demo_files.data = 0;
  }
  stop_demo_sound();
}

/* 002E37F0. Phase zero prepares one battle. Further calls step it.
 * Normal battles finish with status 1. OP playback can schedule the next
 * record (0), exhaust the list (2), or abort it (1). */
int battle_drive(int cursor, int *status) {
  gfx = cursor;
  switch (playback_phase) {
  case 0: {
    int i;
    int team;
    int j;
    int k;
    AssetIndex *db;
    load_bank(0, 2);
    while (bank_pending())
      wait_sound(1);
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
      Demo *d = (Demo *)(demo_files.data +
                         demo_files.offsets[demo_files.first + demo_cursor]);
      play_demo_sound(d->sound, 0, 0, 0, 3, 0);
      while (bank_pending())
        wait_sound(1);
      decode_demo(d, context);
      init_animation(&renderer);
      build_timeline(&active_battle);
    } else {
      init_animation(&renderer);
      build_timeline(&active_battle);
    }
    /* Background, robot and pilot lookups fill the dialogue masks. */
    db = &asset_db;
    load_indices(db);
    {
      for (team = 0; team < 2; team++) {
        TeamInfo *t = &context->teams[team];
        BackgroundIndex *b = background_index(db, t->background);
        t->traits.group = b->group;
        t->traits.subgroup = b->subgroup;
        t->traits.masks = b->masks;
        for (j = 0; j < 8; j++) {
          ActorInfo *m = &t->members[j];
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
    /* Split layers and triples resolve several sources. Other actions look up
     * the selected one. */
    {
      for (i = 0; i < context->action_count; i++) {
        ActionInfo *a = &context->actions[i];
        if (a->split) {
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
    playback_phase++;
    *status = 0;
    break;
  }
  default: {
    text_window.row = 0;
    text_window.column = 0;
    read_playback(&playback);
    text_window.active = 1;
    switch (battle_tick(&active_battle)) {
    case 0:
      *status = 0;
      break;
    case 1:
      destroy_world(&active_battle);
      close_animation(&renderer);
      if (context->alternate) {
        demo_cursor++;
        if (demo_cursor < ((DemoTable *)demo_files.data)->count) {
          playback_phase = 0;
          *status = 0;
        } else {
          release_demo();
          *status = 2;
        }
      } else {
        *status = 1;
        end_cue();
        stop_cues();
      }
      break;
    case 2:
      destroy_world(&active_battle);
      close_animation(&renderer);
      release_demo();
      *status = 1;
      break;
    }
    break;
  }
  }
  gfx = finish(gfx);
  return gfx;
}
