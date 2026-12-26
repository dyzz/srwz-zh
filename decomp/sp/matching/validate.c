#include "menu.h"
extern void clear_request(BattleRequest *), prepare_members(void),
    simplify_setup(void *);
extern int pack_member(PackedActor *, MemberChoice *, u8),
    pack_order(PackedOrder *, s8, u8 *);
extern int tri_index(s16), squad_index(s16), slot_selectable(s8, s8);
extern Unit combination_pilot(Combination *, int);
extern int select_line(Unit *, Unit *, Unit *, Unit *), team_icon(s16),
    resolve_track(s16);
extern u8 request_flag;
static inline int support_on(Team *t, int i) {
  return t->support_status[i] == 1 && t->active.support == i + 1;
}
static inline int extra_on(Team *t, int i) {
  return t->extra_status[i] == 1 && t->active.extra == i + 1;
}
static inline int last_on(Team *t) {
  return t->last_status == 1 && t->active.last == 1;
}

/* 00410260 */
int validate(void *ptr, void *dst) {
  Settings *cfg = ptr;
  BattleRequest *out = dst;
  OptionCopy *opt = &cfg->choices.opts;
  u8 attack = opt->attacker;
  SideCopy *attacker = side_choices(cfg, attack);
  SideCopy *defender = side_choices(cfg, attack ^ 1);
  Team *attackTeam = &cfg->team[attack];
  Team *defenseTeam = &cfg->team[attack ^ 1];
  int i;
  if (!out)
    out = &cfg->request;
  clear_request(out);
  prepare_members();
  simplify_setup(cfg);
  rebuild_teams(cfg);
  {
    u8 attackFlags, defenseFlags;
    u8 attackCount = 0, defenseCount = 0;
    Combination *combo;
    s8 attackOrder[2] = {-1, -1}, defenseOrder[2] = {-1, -1},
       attackIndex[2] = {-1, -1}, defenseIndex[2] = {-1, -1};

    /* First place selected wingmen, then other active wingmen. The forward
     * and inverse maps translate between the packed order and the UI. */
    if (!pack_member(&out->attack[0], &attacker->members[0], 0)) {
      diagnosis[0] = 0;
      diagnosis[1] = 2;
      return -1;
    }
    for (i = 0; i < 2; i++) {
      if (attackTeam->available[i].selected) {
        if (!pack_member(&out->attack[attackCount + 1],
                         &attacker->members[i + 1], 0)) {
          diagnosis[0] = i + 1;
          diagnosis[1] = 2;
          return -1;
        }
        attackOrder[attackCount] = i;
        attackIndex[i] = attackCount;
        attackCount++;
      }
    }
    for (i = 0; i < 2; i++) {
      if (!attackTeam->available[i].selected &&
          attackTeam->available[i].active) {
        if (!pack_member(&out->attack[attackCount + 1],
                         &attacker->members[i + 1], 0)) {
          diagnosis[0] = i + 1;
          diagnosis[1] = 2;
          return -1;
        }
        if (attackTeam->available[i].a &&
            (s16)tri_index(attacker->members[i + 1].key.id.unit) == -1) {
          diagnosis[0] = i + 1;
          diagnosis[1] = 2;
          diagnosis[3] = 6;
          return -1;
        }
        attackOrder[attackCount] = i;
        attackIndex[i] = attackCount;
        attackCount++;
      }
    }
    if (!pack_member(&out->defense[0], &defender->members[0], 0)) {
      diagnosis[0] = 0;
      diagnosis[1] = 3;
      return -1;
    }
    for (i = 0; i < 2; i++) {
      if (defenseTeam->available[i].active) {
        if (!pack_member(&out->defense[defenseCount + 1],
                         &defender->members[i + 1], 0)) {
          diagnosis[0] = i + 1;
          diagnosis[1] = 3;
          return -1;
        }
        if (defenseTeam->available[i].a &&
            (s16)tri_index(defender->members[i + 1].key.id.unit) == -1) {
          diagnosis[0] = i + 1;
          diagnosis[1] = 3;
          diagnosis[3] = 6;
          return -1;
        }
        defenseOrder[defenseCount] = i;
        defenseIndex[i] = defenseCount;
        defenseCount++;
      }
    }
    if (!pack_order(&out->attack_order[0], attacker->slot,
                    &attacker->action[0])) {
      diagnosis[0] = 0;
      diagnosis[1] = 2;
      diagnosis[2] = 4;
      diagnosis[3] = 4;
      return -1;
    }
    attackFlags =
        attack_flags(attacker->members[0].key.id.unit, attacker->slot);
    if (!(u8)slot_selectable(attack, 0)) {
      diagnosis[0] = 0;
      diagnosis[1] = 2;
      diagnosis[2] = 4;
      diagnosis[3] = 7;
      return -1;
    }
    /* Bit 2 requests TRI, bit 3 a combination attack, bit 1 an all-target
     * order. The defender has a separate packing path below. */
    if (attackFlags & 4) {
      out->flags[0] |= 1;
      if (attackCount != 2) {
        diagnosis[1] = 2;
        diagnosis[0] = 8;
        return -1;
      }
      for (i = 0; i < defenseCount; i++)
        pack_order(&out->attack_order[i + 1], attacker->slot,
                   &attacker->action[defenseOrder[i] + 1]);
    } else {
      if (attackFlags & 8) {
        out->flags[0] |= 4;
        {
          combo = &attackTeam->combo;
          out->combos[0].id = combo->id;
          for (i = 0; i < combo->count; i++) {
            MemberChoice choice;
            u8 inTeam = 0;
            switch (combo->from[i]) {
            case 0:
              clear_choice(&choice);
              choice.key.id.unit = combo->units[i].id.unit;
              choice.key.id.variant = combo->units[i].id.variant;
              choice.pilots.units[0].id.unit = combo->pilots[i].id.unit;
              choice.pilots.units[0].id.variant = combo->pilots[i].id.variant;
              out->combos[0].mapping[i] = -1;
              if (choice.pilots.units[0].id.unit == -1) {
                Unit found;
                found = combination_pilot(combo, i);
                choice.pilots.units[0].id.unit = found.id.unit;
                choice.pilots.units[0].id.variant = found.id.variant;
                combo->pilots[i].id.unit = choice.pilots.units[0].id.unit;
                combo->pilots[i].id.variant = choice.pilots.units[0].id.variant;
              }
              break;
            case 1:
              inTeam = 1;
              choice.key = attacker->members[1].key;
              choice.pilots = attacker->members[1].pilots;
              out->flags[0] |= 8 << attackIndex[0];
              out->combos[0].mapping[i] = attackIndex[0] + 1;
              break;
            case 2:
              choice.key = attacker->members[2].key;
              choice.pilots = attacker->members[2].pilots;
              out->flags[0] |= 8 << attackIndex[1];
              inTeam = 1;
              out->combos[0].mapping[i] = attackIndex[1] + 1;
              break;
            }
            if (!pack_member(&out->combos[0].actors[i], &choice, inTeam)) {
              diagnosis[0] = 7;
              diagnosis[1] = 2;
              return -1;
            }
          }
        }
      }
      if (attackFlags & 2) {
        out->flags[0] |= 2;
        for (i = 0; i < defenseCount; i++)
          pack_order(&out->attack_order[i + 1], attacker->slot,
                     &attacker->action[defenseOrder[i] + 1]);
      } else {
        if (attackTeam->available[0].selected ||
            attackTeam->available[1].selected) {
          if (attacker->formation == 1)
            out->formation = 1;
          else
            out->formation = 2;
          for (i = 0; i < 2; i++) {
            int mapped = attackOrder[i];
            if (mapped != -1) {
              s8 wing = mapped;
              if (attackTeam->available[wing].selected) {
                s16 slot = squad_index(attacker->members[wing + 1].key.id.unit);
                if (slot == -1) {
                  diagnosis[0] = i + 1;
                  diagnosis[1] = 2;
                  diagnosis[3] = 5;
                  return -1;
                }
                out->flags[0] |= 32 << i;
                if (out->formation == 2 && defenseCount <= i)
                  slot = 24;
                pack_order(&out->squad[i], slot, &attacker->action[wing + 3]);
              } else if (attackTeam->available[wing].active) {
                out->flags[0] |= 32 << i;
                pack_order(&out->squad[i], 25, &attacker->action[wing + 3]);
              }
            }
          }
        }
        if (extra_on(defenseTeam, 0)) {
          out->flags[1] |= 2048 << defenseIndex[0];
          pack_member(&out->support[1], &defender->members[1], 0);
          out->guard_index = defenseIndex[0] + 1;
        } else if (extra_on(defenseTeam, 1)) {
          out->flags[1] |= 2048 << defenseIndex[1];
          pack_member(&out->support[1], &defender->members[2], 0);
          out->guard_index = defenseIndex[1] + 1;
        } else if (last_on(defenseTeam)) {
          out->flags[1] |= 8192;
          pack_member(&out->support[1], &defender->members[4], 0);
          out->guard_index = 0;
        }
        if (support_on(attackTeam, 0)) {
          out->flags[0] |= 256;
          if (!pack_member(&out->support[0], &attacker->members[3], 0)) {
            diagnosis[0] = 4;
            diagnosis[1] = 2;
            return -1;
          }
          pack_order(&out->support_order, attacker->support_slot,
                     &attacker->action[5]);
          out->repeat = 0;
          if (!(u8)slot_selectable(attack, 3)) {
            diagnosis[0] = 4;
            diagnosis[1] = 2;
            diagnosis[2] = 4;
            diagnosis[3] = 7;
            return -1;
          }
        } else if (support_on(attackTeam, 1)) {
          out->flags[0] |= 512;
          if (!pack_member(&out->support[0], &attacker->members[0], 1)) {
            diagnosis[0] = 5;
            diagnosis[1] = 2;
            return -1;
          }
          pack_order(&out->support_order, attacker->second_slot,
                     &attacker->action[6]);
          out->repeat = 1;
          if (!(u8)slot_selectable(attack, 6)) {
            diagnosis[0] = 5;
            diagnosis[1] = 2;
            diagnosis[2] = 4;
            diagnosis[3] = 7;
            return -1;
          }
        }
      }
    }
    /* A missing counterattack is legal and sets flag 0x400. */
    if (!pack_order(&out->defend_order[0], defender->slot,
                    &defender->action[0])) {
      out->flags[1] |= 1024;
    } else {
      if (!(u8)slot_selectable(attack ^ 1, 0)) {
        diagnosis[0] = 0;
        diagnosis[1] = 3;
        diagnosis[2] = 4;
        diagnosis[3] = 7;
        return -1;
      }
      defenseFlags =
          attack_flags(defender->members[0].key.id.unit, defender->slot);
      if (defenseFlags & 4) {
        out->flags[1] |= 1;
        if (defenseCount != 2) {
          diagnosis[0] = 8;
          diagnosis[1] = 3;
          return -1;
        }
        for (i = 0; i < attackCount; i++)
          pack_order(&out->defend_order[i + 1], defender->slot,
                     &defender->action[attackOrder[i] + 1]);
      } else {
        if (defenseFlags & 8) {
          out->flags[1] |= 4;
          {
            combo = &defenseTeam->combo;
            out->combos[1].id = combo->id;
            for (i = 0; i < combo->count; i++) {
              MemberChoice choice;
              u8 inTeam = 0;
              switch (combo->from[i]) {
              case 0:
                clear_choice(&choice);
                choice.key.id.unit = combo->units[i].id.unit;
                choice.key.id.variant = combo->units[i].id.variant;
                choice.pilots.units[0].id.unit = combo->pilots[i].id.unit;
                choice.pilots.units[0].id.variant = combo->pilots[i].id.variant;
                out->combos[1].mapping[i] = -1;
                if (choice.pilots.units[0].id.unit == -1) {
                  Unit found;
                  found = combination_pilot(combo, i);
                  choice.pilots.units[0].id.unit = found.id.unit;
                  choice.pilots.units[0].id.variant = found.id.variant;
                  combo->pilots[i].id.unit = choice.pilots.units[0].id.unit;
                  combo->pilots[i].id.variant =
                      choice.pilots.units[0].id.variant;
                }
                break;
              case 1:
                inTeam = 1;
                choice.key = defender->members[1].key;
                choice.pilots = defender->members[1].pilots;
                out->flags[1] |= 8 << defenseIndex[0];
                out->combos[1].mapping[i] = defenseIndex[0] + 1;
                break;
              case 2:
                choice.key = defender->members[2].key;
                choice.pilots = defender->members[2].pilots;
                out->flags[1] |= 8 << defenseIndex[1];
                inTeam = 1;
                out->combos[1].mapping[i] = defenseIndex[1] + 1;
                break;
              }
              if (!pack_member(&out->combos[1].actors[i], &choice, inTeam)) {
                diagnosis[0] = 7;
                diagnosis[1] = 3;
                return -1;
              }
            }
          }
        }
        if (defenseFlags & 2) {
          out->flags[1] |= 2;
          for (i = 0; i < attackCount; i++)
            pack_order(&out->defend_order[i + 1], defender->slot,
                       &defender->action[attackOrder[i] + 1]);
        }
      }
    }
    opt->flag = request_flag;
    out->line = select_line(
        &attacker->members[0].pilots.units[0], &attacker->members[0].key,
        &defender->members[0].pilots.units[0], &defender->members[0].key);
    out->groups[0] = attacker->team;
    out->groups[1] = defender->team;
    out->icons[0] = team_icon(attacker->team);
    out->icons[1] = team_icon(defender->team);
    out->music = resolve_track(opt->music);
    out->attacker = opt->attacker;
    return 0;
  }
}
