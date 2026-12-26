/* Native semantic tests for the SP animation timeline. All seven planner
 * functions are the same translation units that are matched against the EE.
 * The unrelated node/resource initializers do not participate in this test. */
#include "ak.h"
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static Context input;
Context *context = &input;
Battle active_battle;
Renderer renderer;
#define actor_groups active_battle.sides
#include "build_split.c"
#include "build_target.c"
#include "build_targets.c"
#include "build_timeline.c"
#include "turn_values.c"

void init_data(void *p) {}
void setup_hud(Hud *hud, int mode) { assert(mode == 11); }
void reset_sequence_state(void) {}
void reset_background(Background *bg) {}
void init_scene_data(SceneLayer *s) {}
void cue_params(u8 a, u8 b, u8 c, u8 d) {}

static void clear_input(void) {
  memset(&input, 0, sizeof(input));
  memset(&active_battle, 0, sizeof(active_battle));
  memset(&renderer.timeline, 0, sizeof(renderer.timeline));
  for (int side = 0; side < 2; side++) {
    TeamInfo *team = &input.teams[side];
    for (int j = 0; j < 8; j++) {
      ActorInfo *actor = &team->members[j];
      actor->profile.hp = actor->profile.max_hp = 400;
      actor->profile.en = actor->profile.max_en = 150;
      actor_groups[side].members[j] = actor;
    }
    team->count = 2;
  }
}

static void boundaries(void) {
  clear_input();
  HitInfo result = {0};
  Target target = {.member = 2, .info = &result};
  const int hp[] = {0, 1, 99, 100, 101, 299, 300, 301, 400};
  const int strong[] = {0, 1, 1, 2, 2, 2, 3, 3, 3};
  for (int side = 0; side < 2; side++) {
    actor_groups[side ^ 1].members[2]->profile.max_hp = 800;
    for (int i = 0; i < 9; i++) {
      target.values[1] = hp[i];
      for (int damage = 49; damage <= 51; damage++) {
        result.amount = damage;
        target.flag = 255;
        target_reaction(&target, actor_groups[side ^ 1].members[2], side);
        assert(target.flag == (damage > 50 ? strong[i] : (i ? 3 : 0)));
      }
    }
    actor_groups[side ^ 1].members[2]->profile.max_hp = 400;
  }
  Values data = {0};
  Status *member = &data.members[2];
  member->hp = 60;
  member->en = 120;
  AttackInfo attack = {.cost = 3};
  Source source = {.member = 2, .info = &attack};
  source_cost(&source, &data);
  assert(member->hp == 60 && member->en == 117);
  assert(source.values[0] == 60 && source.values[1] == 60);
  assert(source.values[2] == 120 && source.values[3] == 117);
  result.amount = 61;
  result.cost = 5;
  result.bank = 0x9002;
  result.expense = 7;
  target_cost(&target, &data, 11);
  assert(target.values[0] == 60 && target.values[1] == 0);
  assert(target.values[2] == 117 && target.values[3] == 92);
  target_cost(&target, &data, 250);
  assert(member->hp == 0 && member->en == 0);
}

static void test_plans(void) {
  for (int side = 0; side < 2; side++)
    for (int split = 0; split < 2; split++)
      for (int mode = 0; mode < 2; mode++)
        for (int down = 0; down < 2; down++)
          for (int choose = 0; choose < 2; choose++) {
            clear_input();
            input.side = side;
            input.action_count = 1;
            input.recompute = choose;
            ActionInfo *a = &input.actions[0];
            a->side = side;
            a->split = split;
            a->layers = 1;
            a->count = 1;
            a->targets = 2;
            a->skip = 1;
            a->split_sources[0].mode = mode;
            a->split_sources[0].cost = 2;
            a->split_hits[0].reaction = down ? 0 : 3;
            a->split_hits[0].amount = down ? 400 : 10;
            a->sources[0].cost = 4;
            a->hits[0].member = 0;
            a->hits[1].member = 1;
            a->charged_member = 1;
            a->charge = 13;
            build_timeline(&active_battle);
            Timeline *l = &renderer.timeline;
            Turn *main = &l->turns[1 + split];
            assert(l->size == 3 + split && l->index == 0);
            assert(l->turns[0].action == NULL &&
                   l->turns[l->size - 1].kind == 3);
            assert(l->turns[0].shots[0].sources[0].values[2] == 150);
            assert(main->kind == 2 && main->action == a);
            assert(main->shots[0].sources[0].values[3] == 146 - 2 * split);
            Hits *hits = &main->shots[0].hits;
            if (split && !mode) {
              Turn *first = &l->turns[1];
              assert(first->kind == 1 && first->swap == 1 && !main->swap);
              assert(first->shots[0].hits.targets[1].values[3] == 137);
              assert(hits->count == 1 && !hits->skip);
              Target *p = &hits->targets[0];
              assert(p->info == &a->hits[down ? 0 : 1]);
              assert(p->values[3] == (down ? 150 : 137));
            } else {
              assert(hits->count == 2 && hits->skip == 1 && main->swap == 1);
              assert(hits->targets[1].values[3] == 137);
            }
          }
  clear_input();
  input.action_count = 2;
  for (int i = 0; i < 2; i++) {
    ActionInfo *a = &input.actions[i];
    a->count = 1;
    a->targets = 3;
    a->layers = 2;
    a->split = 1;
    a->paired = 1;
    a->charged_member = -1;
    for (int j = 0; j < 3; j++) {
      a->hits[j].amount = 90;
      a->hits[j].member = j;
    }
  }
  build_timeline(&active_battle);
  Timeline *l = &renderer.timeline;
  assert(l->size == 6 && l->turns[5].kind == 3);
  assert(l->turns[1].count == 2 && l->turns[3].count == 2);
  for (int j = 0; j < 3; j++) {
    Target *t = &l->turns[4].shots[0].hits.targets[j];
    assert(t->values[0] == 310 && t->values[1] == 220);
  }
}

#ifndef SP_TIMELINE_REPLAY
int main(void) {
  boundaries();
  test_plans();
  return 0;
}
#endif
