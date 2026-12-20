/* Japanese original / The Best / Special Disc, in that order. */
#include "map_setup.h"

void add_member(s8 mode, MapUnit *unit, int explicit_side);
static void find_member(MapUnit *, int *, int *);

/* 00308CF0 / 003090C0 / 0030F1F0
 * The map controller binds the result and encounter, then resets the animation
 * context. */
void begin_battle_setup(Encounter *e, Resolutions *r) {
  resolved = r;
  encounter = e;
  setup_output = &map_animation;
  init_battle_info(setup_output);
}

/* 00308D20 / 003090F0 / 0030F220
 * Seed the squad, visit both sides of every hit, then add partner and backup
 * members. */
void gather_members(void) {
  int i, j, k;
  Squad *team;
  BackupList *back;
  TargetOrder *h;
  SourceOrder *src;
  side_count[0] = 0;
  side_count[1] = 0;
  for (i = 0; i < 2; i++) {
    for (j = 0; j < 8; j++)
      setup_output->teams[i].members[j].unit_id = -1;
  }
  team = encounter->source;
  for (i = 0; i < 3; i++) {
    MapUnit *u = team->members[i];
    if (u)
      add_member(0, u, -1);
  }
  for (i = 0; i < resolved->actions; i++) {
    for (j = 0; j < resolved->counts[i]; j++) {
      src = resolved->results[i][j]->source;
      {
        /* Keep the source member load before the mode byte. This local
         * qualifier controls scheduling. It does not imply an I/O device. */
        MapUnit *member = ((volatile SourceOrder *)src)->member;
        add_member(src->mode, member, -1);
      }
      h = resolved->results[i][j]->target;
      add_member(h->mode, h->member, -1);
    }
  }
  add_member(5, encounter->target->members[0], -1);
  for (i = 0; i < resolved->actions; i++) {
    for (j = 0; j < resolved->active[i]; j++) {
      SourceOrder *s = resolved->results[i][j]->source;
      PartnerList *p = s->partners;
      if (p) {
        int direction = s->mode == 5;
        for (k = 0; k < p->count; k++) {
          MapUnit *u = p->members[k];
          if (u != s->member)
            add_member(4, u, direction);
        }
      }
    }
  }
  for (i = 0; i < resolved->actions; i++) {
    for (j = 0; j < resolved->active[i]; j++) {
      src = resolved->results[i][j]->source;
      back = src->backup;
      if (back) {
        int direction = src->mode == 5;
        for (k = 0; k < back->count; k++) {
          MapUnit *u = back->members[k];
          if (u != src->member)
            add_member(src->mode, u, direction);
        }
      }
    }
  }
}

/* 00309110 / 003094E0 / 0030F610
 * Remove duplicate or zero-HP entries and build the seven pilot slots for an
 * actor. */
void add_member(s8 mode, MapUnit *u, int explicit_side) {
  int index, role;
  int slot, previous;
  int team, i, count;
  int flag;
  MapPilot *p;
  ActorInfo *actor;
  MapPilot *leader;
  if (!u)
    return;
  if (!u->hp)
    return;
  find_member(u, &slot, &previous);
  if (slot >= 0)
    return;
  if (explicit_side < 0) {
    if (!first_side) {
      if ((u8)mode == 0 || (u8)mode == 2 || (u8)mode == 3)
        team = 0;
      else
        team = 1;
    } else {
      if ((u8)mode == 0 || (u8)mode == 2 || (u8)mode == 3)
        team = 1;
      else
        team = 0;
    }
  } else {
    if (!first_side) {
      if (!explicit_side)
        team = 0;
      else
        team = 1;
    } else {
      if (!explicit_side)
        team = 1;
      else
        team = 0;
    }
  }
  role = (u8)mode;
  index = side_count[team];
  actor = &setup_output->teams[team].members[side_count[team]];
  side_members[team][index] = u;
  side_count[team]++;
  actor->profile.max_hp = u->max_hp;
  actor->profile.hp = u->hp;
  actor->profile.max_en = u->max_en;
  actor->profile.en = u->en;
  actor->unit_id = u->model->id;
  actor->other = 0;
  if (role == 2 || role == 7)
    actor->other = 1;
  else if (role == 4) {
    if (explicit_side == 0) {
      for (i = 0; i < 3; i++)
        if (encounter->source->members[i] == u)
          break;
      if (i == 3)
        actor->other = 1;
    } else {
      for (i = 0; i < 3; i++)
        if (encounter->target->members[i] == u)
          break;
      if (i == 3)
        actor->other = 1;
    }
  }
  count = 0;
  for (i = 0; i < 6; i++) {
    p = u->pilots[i];
    if (p) {
      actor->profile.pilots[count].face = pilot_portrait(p->entry->id, 1);
      actor->profile.pilots[count].data = p->entry->text;
      flag = 0;
      if (p->entry->special & 1) {
        if (!stage_variant[0]) {
          if (story_flag(72))
            flag = 1;
        } else {
          if (story_flag(0))
            flag = 1;
        }
      }
      actor->profile.pilots[count].flag = flag;
      count++;
    }
  }
  {
#ifdef SRWZ_MAINLINE
    s16 *g;
    /* Mainline advances by 8 shorts per leader. Its inner scan continues
     * to a negative ID, even across the ends of the two full rows. */
    for (g = pilot_groups;; g += 8) {
      int lead = g[0];
#else
    /* SP caps a row at six extra pilots and stops on the first match. */
    int row;
    for (row = 0;; row++) {
      int lead = pilot_groups[row][0];
#endif

      if (lead < 0)
        break;
      if (lead == u->pilots[0]->entry->id) {
        int j;
        for (j = 1;; j++) {
          int found;
#ifdef SRWZ_MAINLINE
          int id = g[j];
#else
          int id = pilot_groups[row][j];
#endif
          if (id < 0)
            break;
#ifndef SRWZ_MAINLINE
          if (j >= 7)
            break;
#endif
          found = 0;
          for (i = 1; i < 6; i++) {
            MapPilot *p = u->pilots[i];
            if (!p)
              break;
            if (p->entry->id == id) {
              found = 1;
              break;
            }
          }
          if (!found && count < 7) {
            actor->profile.pilots[count].face = id;
            actor->profile.pilots[count].data = pilot_entries[id].text;
            actor->profile.pilots[count].flag = 0;
            count++;
          }
        }
#ifndef SRWZ_MAINLINE
        break;
#endif
      }
    }
  }
  actor->pilot_count = count;
  leader = u->pilots[0];
  actor->states = 0;
  if (pilot_state_a(leader))
    actor->states |= 1;
  if (pilot_state_b(leader))
    actor->states |= 2;
  if (unit_state_a(u))
    actor->states |= 4;
  if (unit_state_b(u))
    actor->states |= 8;
  if (unit_state_c(u))
    actor->states |= 16;
  if (unit_state_d(u))
    actor->states |= 32;
}

/* 00309610 / 003099E0 / 0030FB30
 * Map a source pointer back to the presentation side and its member index. */
static void find_member(MapUnit *u, int *slot, int *side) {
  int s, j;
  for (s = 0; s < 2; s++) {
    for (j = 0; j < side_count[s]; j++) {
      if (u == side_members[s][j]) {
        *slot = j;
        *side = s;
        return;
      }
    }
  }
  *slot = -1;
  *side = -1;
}

/* 00309690 / 00309A60 / 0030FBB0
 * Order sides by faction and read the map tile at [y][x] for each background.
 */
void build_teams(void) {
  Squad *squads[2];
  Squad **a;
  Squad **b;
  s16 x;
  s16 y;
  TeamInfo *p;
  int tile;
  int i, j, n;
  Squad *s;
  a = &encounter->source;
  b = &encounter->target;
  y = (*b)->faction;
  x = (*a)->faction;
  if (x < y) {
    squads[0] = *a;
    squads[1] = encounter->target;
    first_side = 0;
    setup_output->side = 0;
  } else if (y < x) {
    squads[0] = encounter->target;
    squads[1] = *a;
    first_side = 1;
    setup_output->side = 1;
  } else {
    squads[0] = *a;
    squads[1] = encounter->target;
    first_side = 0;
    setup_output->side = 0;
  }
  for (i = 0; i < 2; i++) {
    p = &setup_output->teams[i];
    s = squads[i];
    if (redirect_squad(s))
      s = resolve_squad(squads[i], 1);
    tile = map_grid[s->y][s->x].tile;
    if (squad_layer(s) == 2) {
      p->background = terrain[tile].upper;
      p->flags = 0;
    } else {
      switch (s->layer) {
      case 0:
        p->background = terrain[tile].surface;
        p->flags = 0;
        break;
      case 1:
        p->background = terrain[tile].upper;
        p->flags = 1;
        break;
      case 2:
        p->background = terrain[tile].lower;
        p->flags = 1;
        break;
      }
    }
    p->key = squads[i]->key & 3;
    if (squads[i]->faction < 4)
      p->color = 0;
    else if (squads[i]->faction < 8)
      p->color = 2;
    else if (squads[i]->faction < 12)
      p->color = 3;
    else
      p->color = 1;
  }
  gather_members();
  for (i = 0; i < 2; i++) {
    p = &setup_output->teams[i];
    n = 0;
    for (j = 0; j < side_count[i]; j++) {
      if (!p->members[j].other)
        n++;
    }
    p->count = n;
  }
}

/* 003099E0 / 00309DB0 / 0030FF00
 * Kind 2 checks up to 21 results. Flag collection order differs from final
 * priority. */
int attack_kind(SourceOrder *s, TargetOrder *t) {
  s16 size;
  s16 ids[21];
  FlagPair bits[21];
  int i;
  int low5, low0, low1, low2, low4, high5;
  if (s->kind != 2)
    return action_codes.attack[s->kind];
  if (!has_variants(s->squad, t->squad))
    return 1;
  list_variants(s->squad, (u16)s->index, t->squad, ids, &size, bits);
  low5 = 0;
  low0 = 0;
  low1 = 0;
  low2 = 0;
  low4 = 0;
  high5 = 0;
  for (i = 0; i < 21; i++) {
    if (ids[i] >= 0) {
      if (bits[i].hi.bit5)
        high5 = 1;
      else if (bits[i].lo.bit5)
        low5 = 1;
      else if (!bits[i].hi.bit3) {
        if (bits[i].lo.bit0)
          low0 = 1;
        else if (bits[i].lo.bit1)
          low1 = 1;
        else if (bits[i].lo.bit2)
          low2 = 1;
        else if (bits[i].lo.bit4)
          low4 = 1;
      }
    }
  }
  if (high5)
    return 3;
  if (low1)
    return 5;
  if (low0)
    return 4;
  if (low2)
    return 9;
  if (low4)
    return 7;
  if (low5)
    return 6;
  return 1;
}

/* 00309BC0 / 00309F90 / 003100E0
 * Resolve the source mode of a split action. */
int source_kind(s8 kind, s8 index) {
  if ((u8)kind == 0)
    return 0;
  return action_codes.source[(u8)index];
}

/* 00309BF0 / 00309FC0 / 00310110
 * Clear all 17 fields before handling one action. */
static void clear_work(TurnWork *t) {
  t->selected = 0;
  t->skip = 0;
  t->count = 0;
  t->targets = 0;
  t->layers = 0;
  t->side = 0;
  t->mode = 0;
  t->split = 0;
  t->triple = 0;
  t->wide = 0;
  t->paired = 0;
  t->intro = 0;
  t->guard = 0;
  t->special = 0;
  t->charged = 0;
  t->payer = 0;
  t->charge = 0;
}

/* 00309C40 / 0030A010 / 00310160
 * Keep a target slot for the member who does not take the hit. */
static void no_target(HitInfo *h, MapUnit *u) {
  int member, side;
  find_member(u, &member, &side);
  h->member = member;
  h->cost = 0;
  h->state = 0;
  h->extra = 0;
  h->mark = 0;
  h->form = 0;
  ((u8 *)&h->id)[0] = 0;
  ((u8 *)&h->id)[1] = 0;
  ((u8 *)&h->bank)[1] = 0;
  h->variant = 0;
  h->show = 0;
  h->number = 0;
  h->alternate = 0;
  h->flag = 0;
  h->expense = 0;
  h->amount = 0;
  h->kind = 0;
  h->special = 0;
}

/* 00309CC0 / 0030A090 / 003101E0
 * Only reset the conditional fields here. */
void reset_outcome(HitInfo *h) {
  h->member = 0;
  h->extra = 0;
  h->form = 0;
  ((u8 *)&h->id)[0] = 0;
  h->variant = 0;
  h->show = 0;
  h->flag = 0;
  h->amount = 0;
  h->kind = 0;
  h->special = 0;
}

/* 00309CF0 / 0030A0C0 / 00310210
 * Translate a result into the two independent costs, reaction flags and damage.
 */
void fill_target(HitInfo *h, TurnWork *t, Result *r) {
  int member, side;
  TargetOrder *v;
  u32 flags;
  flags = r->flags;
  v = r->target;
  reset_outcome(h);
  if (v->member) {
    int other = (flags & 0x8000) && (flags & 0xc0000);
    if (!other)
      find_member(v->member, &member, &side);
    else
      find_member(v->cover, &member, &side);
    h->member = member;
    if (flags & 0x30) {
      int raw;
      s16 cost;
      h->extra = 1;
      h->state = action_codes.response[(u8)v->response];
      if (use_response(cost_history, v->payer, v->response))
        raw = response_cost(v->payer, v->squad, v->response);
      else
        raw = 0;
      cost = (s16)raw;
      if (!(flags & 0x100000)) {
        h->cost = cost;
      } else {
        h->cost = 0;
        t->charged = 1;
        t->payer = v->payer;
        if (!t->charge)
          t->charge = cost;
      }
    } else {
      h->extra = 0;
      h->state = 0;
      h->cost = 0;
    }
    if (flags & 0xc0) {
      int raw;
      s16 cost;
      ((u8 *)&h->id)[0] = 1;
      ((u8 *)&h->id)[1] = action_codes.barrier[(u8)v->barrier];
      if (use_barrier(cost_history, v->member, v->barrier))
        raw = barrier_cost(v->member, v->squad, v->barrier);
      else
        raw = 0;
      cost = (s16)raw;
      ((u8 *)&h->bank)[0] = cost;
    } else {
      ((u8 *)&h->id)[0] = 0;
      ((u8 *)&h->id)[1] = 0;
      ((u8 *)&h->bank)[0] = 0;
    }
    if (flags & 0x800) {
      h->mark = v->modifier;
      h->form = 1;
    } else {
      h->mark = 255;
      h->form = 0;
    }
    if (flags & 0x300) {
      ((u8 *)&h->bank)[1] = 0;
      h->variant = 1;
    } else if (flags & 0x400) {
      ((u8 *)&h->bank)[1] = 1;
      h->variant = 1;
    } else
      h->variant = 0;
    h->expense = 0;
#ifndef SRWZ_MAINLINE
    /* SP suppresses the two fallback effect bits in this branch. */
    if (flags & 0x1800)
      flags &= ~0x6000;
#endif
    if (v->effect) {
      h->show = 1;
      h->number = action_codes.effect[v->effect];
      h->alternate = 0;
      h->expense = -get_effect(v->effect)->cost;
    } else if (flags & 0x2000) {
      h->show = 1;
      h->number = 0;
      h->alternate = 1;
    } else if (flags & 0x4000) {
      h->show = 1;
      h->number = 1;
      h->alternate = 1;
    } else
      h->show = 0;
    if (v->amount)
      h->flag = 0;
    else if (flags & 0x802)
      h->flag = 2;
    else
      h->flag = 1;
    h->amount = v->amount;
    if (flags & 8)
      h->kind = 1;
    else
      h->kind = 0;
    if (flags & 0x1000)
      h->special = 1;
    else
      h->special = 0;
    if (flags & 0xc0000) {
      t->guard = v->member;
      t->skip = 1;
    }
  }
}

/* 0030A060 / 0030A430 / 003105A0
 * Result bit 15 marks the sources in the separate two-slot group. */
void collect_split_sources(ActionInfo *a, TurnWork *t, int k) {
  int member, side, alt;
  int i, count = 0, skipped = 0, special = 0;
  u32 flags;
  MapUnit *guard = 0;
  for (i = 0; i < resolved->counts[k]; i++) {
    Result *r = resolved->results[k][i];
    SourceOrder *s;
    TargetOrder *h;
    flags = r->flags;
    s = r->source;
    h = r->target;
    if (flags & 0x8000) {
      AttackInfo *p = &a->split_sources[count];
      p->mode = source_kind((s8)s->kind, encounter->kinds[s->index]);
      p->cost = s->cost;
      if (s->weapon >= 0)
        *(int *)&p->state = s->weapon;
      else {
        int id = choose_form(s->member, &alt);
        if (id >= 0)
          *(int *)&p->state = id;
        else
          *(int *)&p->state = alt;
      }
      find_member(s->member, &member, &side);
      p->member = member;
      if (flags & 0xc0000) {
        skipped = 1;
        guard = h->member;
        if (h->flags & 1)
          special = 1;
      }
      count++;
    }
  }
  if (count) {
    t->split = 1;
    t->layers = count;
    if (skipped) {
      t->guard = guard;
      t->special = special;
      t->skip = 1;
    }
  }
}

/* 0030A250 / 0030A620 / 00310790
 * Use the same bit for the corresponding pair of targets. */
void collect_split_hits(ActionInfo *a, TurnWork *t, int k) {
  int i, n = 0;
  for (i = 0; i < resolved->counts[k]; i++) {
    Result *r = resolved->results[k][i];
    if (r->flags & 0x8000) {
      fill_target(&a->split_hits[n], t, r);
      n++;
    }
  }
}

/* 0030A320 / 0030A6F0 / 00310860
 * Build the regular sources from the first non-split result. */
void collect_sources(ActionInfo *a, TurnWork *t, int k) {
  int member, side;
  int i, count = 0;
  SourceOrder *s;
  TargetOrder *h;
  BackupList *b;
  CombinedList *c;
  for (i = 0; i < resolved->counts[k]; i++) {
    Result *r = resolved->results[k][i];
    s = r->source;
    h = r->target;
    if (!(r->flags & 0x8000))
      break;
  }
  if (i == resolved->counts[k]) {
    t->count = 0;
    return;
  }
  b = s->backup;
  c = s->combined;
  if (c && !s->kind) {
    for (i = 0; i < c->count; i++) {
      AttackInfo *p = &a->sources[count];
      p->mode = attack_kind(s, h);
      p->cost = combined_cost(c->members[i], c->weapons[i]);
      *(int *)&p->state = c->forms[i];
      find_member(c->members[i], &member, &side);
      p->member = member;
      count++;
    }
  } else {
    AttackInfo *p = &a->sources[count];
    p->mode = attack_kind(s, h);
    p->cost = s->cost;
    *(int *)&p->state = s->weapon;
    find_member(s->member, &member, &side);
    p->member = member;
    count++;
    if (s->kind) {
      t->count = count;
      return;
    }
    if (b) {
      for (i = 0; i < b->count; i++) {
        AttackInfo *p = &a->sources[count];
        p->mode = attack_kind(s, h);
        p->cost = 0;
        *(int *)&p->state = secondary_form(b->members[i]);
        find_member(b->members[i], &member, &side);
        p->member = member;
        count++;
      }
    }
  }
  t->count = count;
  if (b)
    t->triple = 1;
  if (c) {
    int id;
    int selected;
    t->wide = 1;
    id = link_id(s->member->model->id, s->weapon);
    selected = 0;
    if ((u8)id < AK_VERSION(35, 36)) {
      selected = link_slot(id, s->member->model->id);
      if (selected < 0)
        selected = 0;
    }
    t->selected = selected;
  }
  if (s->weapon_info && (*s->weapon_info)->paired)
    t->paired = 1;
}

/* 0030A600 / 0030A9D0 / 00310B40
 * Keep cover targets in the right order and expand multi-target attacks. */
void collect_hits(ActionInfo *a, TurnWork *t, int k) {
  int i, count = 0, all;
  TargetOrder *h;
  u32 flags;
  SourceOrder *s;
  Result *r;
  for (i = 0; i < resolved->counts[k]; i++) {
    r = resolved->results[k][i];
    flags = r->flags;
    s = r->source;
    h = r->target;
    if (!(flags & 0x8000))
      break;
  }
  if (i == resolved->counts[k]) {
    t->targets = 0;
    return;
  }
  all = 0;
  if (s->weapon_info && ((*s->weapon_info)->paired || (*s->weapon_info)->multi))
    all = 1;
  if (!all) {
    if (flags & 0xc0000) {
      if (t->special) {
        fill_target(&a->hits[count], t, r);
        no_target(&a->hits[count + 1], t->guard);
        count += 2;
      } else {
        no_target(&a->hits[count], h->cover);
        fill_target(&a->hits[count + 1], t, r);
        count += 2;
      }
    } else {
      fill_target(&a->hits[count], t, r);
      count++;
    }
  } else {
    for (i = 0; i < resolved->counts[k]; i++) {
      fill_target(&a->hits[count], t, resolved->results[k][i]);
      count++;
    }
  }
  t->targets = count;
}

/* 0030A800 / 0030ABD0 / 00310D40
 * Combine the two groups and pack the work record into ActionInfo. */
void build_action(ActionInfo *a, TurnWork *t, int k) {
  Result *r;
  int member, side;
  clear_work(t);
  collect_split_sources(a, t, k);
  collect_split_hits(a, t, k);
  collect_sources(a, t, k);
  collect_hits(a, t, k);
  r = resolved->results[k][0];
  if (r->source->mode != 5)
    t->side = first_side;
  else
    t->side = 1 - first_side;
  if (r->source->mode == 0) {
    if (!resolved->counter)
      t->mode = 0;
    else
      t->mode = 1;
  } else if (r->source->mode == 2)
    t->mode = 2;
  else if (r->source->mode == 3)
    t->mode = 3;
  else {
    if (!resolved->counter)
      t->mode = 1;
    else
      t->mode = 0;
  }
  if (r->source->mode == 5 && resolved->counter)
    t->intro = 1;
  a->selected = t->selected;
  a->skip = t->skip;
  a->count = t->count;
  a->targets = t->targets;
  a->layers = t->layers;
  a->side = t->side;
  a->mode = t->mode;
  a->split = t->split;
  a->triple = t->triple;
  a->wide = t->wide;
  a->paired = t->paired;
  a->intro = t->intro;
  if (t->charged) {
    find_member(t->payer, &member, &side);
    a->charged_member = member;
    a->charge = t->charge;
  } else {
    a->charged_member = -1;
    a->charge = 0;
  }
}

/* 0030AA30 / 0030AE00 / 00310F70
 * Map the encounter override and stage settings to the engine mode. */
void configure_playback(void) {
  if (encounter->playback_id < 0) {
#ifdef SRWZ_MAINLINE
    select_animation_mode(setup_output, 0, stage_bits[0].sequence,
                          stage_info[stage_id[0]].id, 0);
#else
    select_animation_mode(setup_output, 1, stage_bits[0].sequence != 0, 0,
                          stage_info[stage_id[0]].id, 0);
#endif
  } else {
#ifdef SRWZ_MAINLINE
    select_animation_mode(setup_output, 5, stage_bits[0].sequence,
                          encounter->playback_id, encounter->option);
#else
    select_animation_mode(setup_output, 1, stage_bits[0].sequence != 0, 1,
                          encounter->playback_id, encounter->option);
#endif
  }
}

/* 0030AAD0 / 0030AEA0 / 00311020
 * Finish the context and switch the playback configuration after all actions.
 */
void prepare_animation(void) {
  int i, n;
  build_teams();
  n = resolved->actions;
  setup_output->action_count = n;
  clear_costs(cost_history);
  for (i = 0; i < n; i++)
    build_action(&setup_output->actions[i], &action_work[i], i);
  configure_playback();
}

/* Each conversion table starts on a 16-byte row. The response lookup
 * gains one nonzero entry in Special Disc. */
const ActionCodes action_codes = {
    {0, 1, 3, 5, 3, 9, 10, 8, 8, 8, 2, 2, 2, 1, 4},
    {0, 3, 1, 2, 1, 5, 4, 6, 7, 1},
    {0, 7, 0, 6, 5, 1, 4, 2, 3},
    {7, 6, 0, 1, 3, 2, 4, 5, 7, AK_VERSION(0, 5)},
    {0, 2, 1, 4, 3},
};

/* 94 leader records and one end marker. A full record has no internal
 * -1 before its final padding short. */
// clang-format off
#ifdef SRWZ_MAINLINE
s16 pilot_groups[] = {
  21, 22, 23, -1, -1, -1, -1, 0,
  44, 47, 49, -1, -1, -1, -1, 0,
  45, 47, 49, -1, -1, -1, -1, 0,
  65, 67, 69, -1, -1, -1, -1, 0,
  88, 99, -1, -1, -1, -1, -1, 0,
  89, 99, 104, -1, -1, -1, -1, 0,
  90, 91, 92, 99, 104, -1, -1, 0,
  123, 125, 126, -1, -1, -1, -1, 0,
  124, 125, 126, -1, -1, -1, -1, 0,
  137, 153, 150, 149, -1, -1, -1, 0,
  138, 153, 150, 149, -1, -1, -1, 0,
  139, 153, 150, 149, -1, -1, -1, 0,
  140, 153, 150, 149, -1, -1, -1, 0,
  141, 144, 146, 153, -1, -1, -1, 0,
  142, 144, 146, 153, -1, -1, -1, 0,
  148, 150, 149, -1, -1, -1, -1, 0,
  158, 159, 160, -1, -1, -1, -1, 0,
  164, 144, 146, -1, -1, -1, -1, 0,
  170, 182, -1, -1, -1, -1, -1, 0,
  172, 174, -1, -1, -1, -1, -1, 0,
  178, 179, -1, -1, -1, -1, -1, 0,
  189, 190, -1, -1, -1, -1, -1, 0,
  209, 210, 211, -1, -1, -1, -1, 0,
  285, 288, -1, -1, -1, -1, -1, 0,
  286, 288, -1, -1, -1, -1, -1, 0,
  320, 325, -1, -1, -1, -1, -1, 0,
  322, 325, -1, -1, -1, -1, -1, 0,
  323, 325, -1, -1, -1, -1, -1, 0,
  327, 325, -1, -1, -1, -1, -1, 0,
  328, 325, -1, -1, -1, -1, -1, 0,
  329, 325, -1, -1, -1, -1, -1, 0,
  331, 333, 334, -1, -1, -1, -1, 0,
  335, 325, -1, -1, -1, -1, -1, 0,
  336, 325, -1, -1, -1, -1, -1, 0,
  337, 325, -1, -1, -1, -1, -1, 0,
  338, 325, -1, -1, -1, -1, -1, 0,
  340, 325, -1, -1, -1, -1, -1, 0,
  341, 325, -1, -1, -1, -1, -1, 0,
  344, 325, -1, -1, -1, -1, -1, 0,
  345, 325, -1, -1, -1, -1, -1, 0,
  346, 325, -1, -1, -1, -1, -1, 0,
  350, 325, -1, -1, -1, -1, -1, 0,
  354, 325, -1, -1, -1, -1, -1, 0,
  382, 387, 388, -1, -1, -1, -1, 0,
  383, 387, -1, -1, -1, -1, -1, 0,
  384, 387, 441, -1, -1, -1, -1, 0,
  385, 387, 388, -1, -1, -1, -1, 0,
  386, 387, 388, -1, -1, -1, -1, 0,
  391, 431, 388, -1, -1, -1, -1, 0,
  392, 431, 388, -1, -1, -1, -1, 0,
  393, 431, 388, -1, -1, -1, -1, 0,
  394, 431, 388, -1, -1, -1, -1, 0,
  395, 431, 388, -1, -1, -1, -1, 0,
  396, 431, 388, -1, -1, -1, -1, 0,
  397, 431, 388, -1, -1, -1, -1, 0,
  398, 431, 388, -1, -1, -1, -1, 0,
  399, 431, 388, -1, -1, -1, -1, 0,
  400, 431, 388, -1, -1, -1, -1, 0,
  401, 431, 388, -1, -1, -1, -1, 0,
  402, 431, 388, -1, -1, -1, -1, 0,
  403, 431, -1, -1, -1, -1, -1, 0,
  404, 431, -1, -1, -1, -1, -1, 0,
  405, 431, -1, -1, -1, -1, -1, 0,
  406, 431, -1, -1, -1, -1, -1, 0,
  407, 431, -1, -1, -1, -1, -1, 0,
  408, 431, -1, -1, -1, -1, -1, 0,
  409, 431, -1, -1, -1, -1, -1, 0,
  410, 431, -1, -1, -1, -1, -1, 0,
  411, 431, -1, -1, -1, -1, -1, 0,
  412, 431, -1, -1, -1, -1, -1, 0,
  413, 431, -1, -1, -1, -1, -1, 0,
  417, 425, -1, -1, -1, -1, -1, 0,
  418, 421, 425, 423, -1, -1, -1, 0,
  420, 421, 425, 423, -1, -1, -1, 0,
  473, 451, -1, -1, -1, -1, -1, 0,
  530, 533, -1, -1, -1, -1, -1, 0,
  541, 544, 546, -1, -1, -1, -1, 0,
  542, 544, 546, -1, -1, -1, -1, 0,
  556, 572, 562, 564, 567, 566, 571, 0,
  557, 572, 562, 564, 567, 566, 571, 0,
  558, 572, -1, -1, -1, -1, -1, 0,
  559, 572, 562, 564, 567, -1, -1, 0,
  560, 572, 562, 564, 567, -1, -1, 0,
  574, 568, -1, -1, -1, -1, -1, 0,
  587, 592, -1, -1, -1, -1, -1, 0,
  588, 592, -1, -1, -1, -1, -1, 0,
  589, 592, -1, -1, -1, -1, -1, 0,
  590, 592, -1, -1, -1, -1, -1, 0,
  604, 606, 608, -1, -1, -1, -1, 0,
  652, 655, -1, -1, -1, -1, -1, 0,
  656, 662, -1, -1, -1, -1, -1, 0,
  657, 662, -1, -1, -1, -1, -1, 0,
  658, 659, 660, 662, -1, -1, -1, 0,
  673, 676, -1, -1, -1, -1, -1, 0,
  -1, 0, 0, 0, 0, 0, 0, 0,
};

#else
s16 pilot_groups[][8] = {
  {21, 22, 23, -1, -1, -1, -1, 0},
  {44, 47, 49, -1, -1, -1, -1, 0},
  {45, 47, 49, -1, -1, -1, -1, 0},
  {65, 67, 69, -1, -1, -1, -1, 0},
  {88, 99, -1, -1, -1, -1, -1, 0},
  {89, 99, 104, -1, -1, -1, -1, 0},
  {90, 91, 92, 99, 104, -1, -1, 0},
  {123, 125, 126, -1, -1, -1, -1, 0},
  {124, 125, 126, -1, -1, -1, -1, 0},
  {137, 153, 150, 149, -1, -1, -1, 0},
  {138, 153, 150, 149, -1, -1, -1, 0},
  {139, 153, 150, 149, -1, -1, -1, 0},
  {140, 153, 150, 149, -1, -1, -1, 0},
  {141, 144, 146, 153, -1, -1, -1, 0},
  {142, 144, 146, 153, -1, -1, -1, 0},
  {148, 150, 149, -1, -1, -1, -1, 0},
  {158, 159, 160, -1, -1, -1, -1, 0},
  {164, 144, 146, -1, -1, -1, -1, 0},
  {170, 182, -1, -1, -1, -1, -1, 0},
  {172, 174, -1, -1, -1, -1, -1, 0},
  {178, 179, -1, -1, -1, -1, -1, 0},
  {190, 192, -1, -1, -1, -1, -1, 0},
  {212, 213, 214, -1, -1, -1, -1, 0},
  {294, 297, -1, -1, -1, -1, -1, 0},
  {295, 297, -1, -1, -1, -1, -1, 0},
  {330, 335, -1, -1, -1, -1, -1, 0},
  {332, 335, -1, -1, -1, -1, -1, 0},
  {333, 335, -1, -1, -1, -1, -1, 0},
  {337, 335, -1, -1, -1, -1, -1, 0},
  {338, 335, -1, -1, -1, -1, -1, 0},
  {339, 335, -1, -1, -1, -1, -1, 0},
  {341, 343, 344, -1, -1, -1, -1, 0},
  {345, 335, -1, -1, -1, -1, -1, 0},
  {346, 335, -1, -1, -1, -1, -1, 0},
  {347, 335, -1, -1, -1, -1, -1, 0},
  {348, 335, -1, -1, -1, -1, -1, 0},
  {350, 335, -1, -1, -1, -1, -1, 0},
  {351, 335, -1, -1, -1, -1, -1, 0},
  {354, 335, -1, -1, -1, -1, -1, 0},
  {355, 335, -1, -1, -1, -1, -1, 0},
  {356, 335, -1, -1, -1, -1, -1, 0},
  {364, 335, -1, -1, -1, -1, -1, 0},
  {368, 335, -1, -1, -1, -1, -1, 0},
  {396, 401, 402, -1, -1, -1, -1, 0},
  {397, 401, -1, -1, -1, -1, -1, 0},
  {398, 401, 455, -1, -1, -1, -1, 0},
  {399, 401, 402, -1, -1, -1, -1, 0},
  {400, 401, 402, -1, -1, -1, -1, 0},
  {405, 445, 402, -1, -1, -1, -1, 0},
  {406, 445, 402, -1, -1, -1, -1, 0},
  {407, 445, 402, -1, -1, -1, -1, 0},
  {408, 445, 402, -1, -1, -1, -1, 0},
  {409, 445, 402, -1, -1, -1, -1, 0},
  {410, 445, 402, -1, -1, -1, -1, 0},
  {411, 445, 402, -1, -1, -1, -1, 0},
  {412, 445, 402, -1, -1, -1, -1, 0},
  {413, 445, 402, -1, -1, -1, -1, 0},
  {414, 445, 402, -1, -1, -1, -1, 0},
  {415, 445, 402, -1, -1, -1, -1, 0},
  {416, 445, 402, -1, -1, -1, -1, 0},
  {417, 445, -1, -1, -1, -1, -1, 0},
  {418, 445, -1, -1, -1, -1, -1, 0},
  {419, 445, -1, -1, -1, -1, -1, 0},
  {420, 445, -1, -1, -1, -1, -1, 0},
  {421, 445, -1, -1, -1, -1, -1, 0},
  {422, 445, -1, -1, -1, -1, -1, 0},
  {423, 445, -1, -1, -1, -1, -1, 0},
  {424, 445, -1, -1, -1, -1, -1, 0},
  {425, 445, -1, -1, -1, -1, -1, 0},
  {426, 445, -1, -1, -1, -1, -1, 0},
  {427, 445, -1, -1, -1, -1, -1, 0},
  {431, 439, -1, -1, -1, -1, -1, 0},
  {432, 435, 439, 437, -1, -1, -1, 0},
  {434, 435, 439, 437, -1, -1, -1, 0},
  {491, 465, -1, -1, -1, -1, -1, 0},
  {549, 552, -1, -1, -1, -1, -1, 0},
  {561, 564, 566, -1, -1, -1, -1, 0},
  {562, 564, 566, -1, -1, -1, -1, 0},
  {576, 592, 582, 584, 587, 586, 591, 0},
  {577, 592, 582, 584, 587, 586, 591, 0},
  {578, 592, -1, -1, -1, -1, -1, 0},
  {579, 592, 582, 584, 587, -1, -1, 0},
  {580, 592, 582, 584, 587, -1, -1, 0},
  {594, 588, -1, -1, -1, -1, -1, 0},
  {608, 613, -1, -1, -1, -1, -1, 0},
  {609, 613, -1, -1, -1, -1, -1, 0},
  {610, 613, -1, -1, -1, -1, -1, 0},
  {611, 613, -1, -1, -1, -1, -1, 0},
  {625, 627, 629, -1, -1, -1, -1, 0},
  {674, 677, -1, -1, -1, -1, -1, 0},
  {678, 684, -1, -1, -1, -1, -1, 0},
  {679, 684, -1, -1, -1, -1, -1, 0},
  {680, 681, 682, 684, -1, -1, -1, 0},
  {695, 698, -1, -1, -1, -1, -1, 0},
  {-1, 0, 0, 0, 0, 0, 0, 0},
};
#endif
// clang-format on
