/* The three target passes are invoked in scene_tick order. Capture the
 * submitted pointers and local transforms, without emulating the GS. */
#include "ak.h"
#include "digits.c"
#include "draw_gate.c"
#include "draw_meter.c"
#include "draw_notice_effects.c"
#include "draw_panel.c"
#include "draw_primary.c"
#include "draw_secondary.c"
#include "draw_target_a.c"
#include "draw_target_b.c"
#include "draw_target_c.c"
#include "draw_target_marker.c"
#include "gate.c"
#include "gate_icon.c"
#include "init_battle_info.c"
#include "init_members.c"
#include "init_meter.c"
#include "init_notice.c"
#include "meter_digits.c"
#include "notice_badges.c"
#include "notice_draw.c"
#include "notice_face.c"
#include "notice_icons.c"
#include "notice_numbers.c"
#include "notices.c"
#include "panel.c"
#include "primary.c"
#include "secondary.c"
#include "start_secondary.c"
#include "target_panel.c"
#include "update_meters.c"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

Transform panel_default;
Renderer renderer;
Actors actor_groups[2];
int front_side;
const float target_depth = 16;

static Transform parent;
static int total, rotations, randoms, random_value;
static void *submitted[128];
static float rotation[3];

void combine_matrix(Transform *t, Transform *base) {
  assert(t && base == &parent);
}
void rotate_xy(Matrix *m, float angle) {
  assert(m && rotations < 3);
  rotation[rotations++] = angle;
}
void draw_node(Renderer *r, Transform *t, void *node) {
  assert(r == &renderer && t && node && total < 128);
  submitted[total++] = node;
}
int next_random(void) {
  randoms++;
  return random_value;
}
static void near(float a, float b) { assert(fabsf(a - b) < 0.00001f); }

static void check_init(void) {
  Context c;
  memset(&c, 0x33, sizeof c);
  init_battle_info(&c);
  assert(c.action_count == 2);
  for (int i = 0; i < 2; i++) {
    TeamInfo *t = &c.teams[i];
    assert(t->flags == 1 && t->background == 0);
    for (int j = 0; j < 8; j++) {
      ActorInfo *m = &t->members[j];
      assert(m->profile.max_hp == 5000 && m->profile.hp == 5000);
      assert(m->profile.max_en == 200 && m->profile.en == 200);
      for (int k = 0; k < 7; k++) {
        Pilot *p = &m->profile.pilots[k];
        assert(p->face == (k ? -1 : 0) && p->standard == -1 && !p->data);
      }
    }
  }
  for (int i = 0; i < 3; i++) {
    ActionInfo *a = &c.actions[i];
    for (int j = 0; j < 4; j++)
      assert(!a->sources[j].member && !a->sources[j].cost);
    for (int j = 0; j < 3; j++)
      assert(!a->hits[j].member && !a->hits[j].cost &&
             a->hits[j].amount == 0x33333333);
    for (int j = 0; j < 2; j++)
      assert(!a->split_sources[j].cost && !a->split_hits[j].member);
  }
}

static void check_meter(int kind, int max, int level) {
  Meter m = {0};
  init_meter(&m, kind);
  m.maximum = max;
  m.from = level;
  m.to = 0;
  total = 0;
  tick_meter(&m, 0);
  draw_meter(&m, &parent);
  int width = kind ? 56 : 104, slots = kind ? 3 : 6, limit = kind ? 999 : 99999;
  assert(m.color[0] == 128 && m.color[3] == 128);
  assert(m.color[1] == (level * 10 > max ? 128 : 0));
  assert(m.color[2] == (level * 4 > max ? 128 : 0));
  assert(m.now == level && m.filled.image.u == width * level / max);
  assert(submitted[0] == &m.label && submitted[total - 2] == &m.empty &&
         submitted[total - 1] == &m.filled);
  int n = 0, v = level;
  do {
    Sprite *s = &m.digits[n].image;
    assert(submitted[1 + n] == &m.digits[n]);
    assert(s->du == (level > limit ? 160 : 16 * (v % 10)));
    assert(s->cx == (kind ? 0 : 48) - 16 * n && s->cy == (kind ? 6 : -22));
    if (level <= limit)
      assert(!memcmp(s->color, m.color, 4));
    n++;
    v /= 10;
  } while (level > limit ? n < slots : v > 0);
  assert(total == 3 + n);
}

static void setup_values(Meter *m, int maximum, int start, int end) {
  m->maximum = maximum;
  m->from = start;
  m->to = end;
}
static void check_targets(int offset, int count, int emit) {
  TargetPanel panel = {0};
  TeamInfo team = {0};
  Notice items[3] = {0};
  int times[8] = {0, 5, 20, 5, 5, 30, 50, 5};
  int dy[] = {-120, -88, -72, -72};
  int x[] = {64, 84, 84}, y[] = {24, 48, 72};
  float angle[] = {1.74533f, -1.5708f, -0.7854f};
  init_targets(&panel);
  panel.count = count;
  team.color = 0x21;
  actor_groups[0].team = &team;
  for (int i = 0; i < count; i++) {
    Notice *n = &items[i];
    panel.items[i] = n;
    init_notice(n);
    place_notice(n, i);
    setup_values(&n->hp, 5000, 4800, 300);
    setup_values(&n->en, 200, 50, 20);
    n->face.flag = i == 0;
    for (int k = 0; k < 3; k++)
      add_target_notice(n, k);
    draw_target_number(n, 2);
  }
  show_targets(&panel, 1, 3);
  int step = 0;
  for (int state = 1; state <= 7; state++) {
    for (int t = 0; t < times[state]; t++, step++) {
      total = randoms = rotations = 0;
      random_value = step;
      assert(panel.state == state && panel.time == t);
      draw_target_a(&panel, &parent, offset);
      assert(total == count * 2 + 1 && rotations == count);
      assert(submitted[total - 1] == &panel.icon &&
             panel.icon.image.cy == dy[offset] + 8);
      /* The face uses the ready bit from the preceding draw_target_c. */
      int shakes = step >= 36 && step <= 65;
      assert(randoms == shakes);
      for (int i = 0; i < count; i++) {
        Notice *n = &items[i];
        int rev = count - 1 - i;
        float turn = state == 1 ? 1 - t / 5.f : state == 7 ? t / 5.f : 0;
        assert(n->base.image.m[2] == 10);
        assert(submitted[2 * rev] == &n->base &&
               submitted[2 * rev + 1] == &n->face);
        near(rotation[rev], angle[i] * turn);
        near(n->transforms[0].local.translation.v[0], 164);
        near(n->transforms[0].local.translation.v[1], dy[offset]);
        near(n->transforms[3].local.translation.v[0], x[i]);
        near(n->transforms[3].local.translation.v[1],
             y[i] + dy[offset] + (!i && shakes ? 8 - (step & 15) : 0));
      }
      total = 0;
      draw_target_b(&panel, &parent, offset);
      assert(total == (count - 1) * (state == 1 ? 6 : state <= 4 ? 7 : 0));
      if (state <= 4)
        for (int i = 1; i < count; i++) {
          for (int j = 0; j < 3; j++) {
            int alpha = state == 1   ? (j < t / 2    ? 128
                                        : j == t / 2 ? (t % 2) * 64
                                                     : 0)
                        : state == 4 ? (int)(128 * (1 - t / 5.f))
                                     : 128;
            assert(items[i].top[j].image.color[3] == alpha);
            assert(items[i].middle[j].image.color[3] == alpha);
          }
        }
      total = 0;
      draw_target_c(&panel, &parent, offset);
      assert((total > 0) == (state >= 3));
      for (int i = 0; i < count; i++) {
        Notice *n = &items[i];
        assert(n->face.ready == (state == 5));
        if (state >= 3) {
          float fraction = state < 5 ? 0 : state == 5 ? t / 30.f : 1;
          int hp = (int)(4800.f - 4500.f * fraction);
          int en = (int)(50.f - 30.f * fraction);
          assert(n->hp.now == hp && n->en.now == en);
          assert(n->hp.filled.image.u == 104 * hp / 5000 &&
                 n->en.filled.image.u == 56 * en / 200);
          near(n->transforms[1].local.scale.v[1], state == 3 ? t / 5.f : 1);
          near(n->transforms[1].local.translation.v[0], x[i]);
          near(n->transforms[1].local.translation.v[1], dy[offset] + y[i]);
        }
      }
      if (emit) {
        Notice *n = &items[0];
        printf("%d %d %d %d %d %d %d %d %d %d\n", step, state, t, randoms,
               n->hp.now, n->hp.filled.image.u, n->hp.color[1] + n->hp.color[2],
               n->en.now, n->en.filled.image.u,
               n->en.color[1] + n->en.color[2]);
      }
      step_targets(&panel);
    }
  }
  assert(step == 120 && !panel.state && !panel.time);
  for (int i = 0; i < 3; i++)
    assert(!panel.items[i]);
  total = 0;
  draw_target_a(&panel, &parent, offset);
  draw_target_b(&panel, &parent, offset);
  draw_target_c(&panel, &parent, offset);
  assert(!total);
  actor_groups[0].team = NULL;
}

static void check_digits(int index, int kind) {
  int dy[] = {36, 28, 20, 20};
  Primary p = {0};
  init_primary(&p);
  display_amount(&p, 123456, kind);
  start_primary(&p);
  int delay = kind ? 21 : 1;
  for (int i = 0; i < delay + 65; i++) {
    total = 0;
    draw_primary(&p, &parent, index);
    int step = i - delay;
    assert(total == (step < 0 ? 0 : 6));
    for (int j = 0; j < total; j++) {
      int k = step < 12 ? j : 5 - j;
      Icon *d = &p.digits[k];
      assert(submitted[j] == d && d->image.du == 48 * (6 - k));
      assert(d->image.m[2] == 32 + 8 * kind && d->image.cx == 96 - 48 * k &&
             d->image.cy == -20);
      near(p.poses[k].local.translation.v[1], dy[index]);
      if (step < 12) {
        float f = k > step / 3   ? 0
                  : k < step / 3 ? 0.5f
                                 : 1.25f - 0.25f * (step % 3);
        near(p.poses[k].local.scale.v[0], f);
        near(p.poses[k].local.scale.v[1], f);
      }
      if (step >= 60)
        near(p.poses[k].world.rgba.v[3], 1 - (step - 60) / 5.f);
    }
    step_primary(&p);
  }
  assert(!p.widget.state);
}

static void check_other_layers(int index) {
  int dy[] = {-120, -88, -72, -72};
  Gate g = {0};
  init_gate(&g);
  for (int k = 0; k < 10; k++) {
    start_gate(&g, k);
    for (int i = 0; i < 60; i++) {
      total = 0;
      draw_gate(&g, &parent, index);
      assert(total == 1 + (k > 2));
      near(g.pose.local.translation.v[0], -156);
      near(g.pose.local.translation.v[1], 12 + dy[index]);
      if (k > 2)
        assert(g.icons[1].image.cx == g.icons[0].image.cx + 152);
      step_widget(&g.widget);
    }
    assert(!g.widget.state);
  }
  Panel p = {0};
  init_panel(&p);
  start_panel(&p);
  for (int i = 0; i < 27; i++) {
    total = 0;
    draw_panel(&p, &parent, index);
    assert(total == (i != 0));
    if (i >= 22) {
      near(p.pose.local.scale.v[0], 0.5f + 0.75f * (i - 22) / 5.f);
      near(p.pose.world.rgba.v[3], 1 - (i - 22) / 5.f);
    }
    step_panel(&p);
  }
  assert(!p.state);
  Secondary s = {0};
  init_secondary(&s);
  reset_secondary(&s, 0);
  Notice *n = s.item;
  init_notice(n);
  set_extra_icon(&s, 1);
  set_form_icon(&s, 0);
  set_special_icon(&s);
  set_alt_number(&s, 1);
  start_secondary(&s);
  n->extra[1].image.dv = 303;
  for (int i = 0; i < 60; i++) {
    total = 0;
    draw_secondary(&s, &parent, index);
    near(s.pose.local.translation.v[0], -96);
    near(s.pose.local.translation.v[1], 12 + dy[index]);
    assert(total == 10 + (i >= 15 && i < 20));
    if (i >= 15 && i < 20) {
      /* Unlike draw_notice_effects, both operands point to the second icon. */
      assert(submitted[9] == &n->extra[1] && submitted[10] == &n->extra[0]);
      assert(n->extra[1].image.dv == 303);
      assert(n->extra[0].image.dv == 216 &&
             n->extra[0].image.color[3] == 128 * (i - 15) / 5);
    }
    step_widget(&s.widget);
  }
  assert(!s.widget.state);
  total = 0;
  draw_notice_effects(n, &parent, 1, 0.5f, 3, index);
  assert(n->extra[1].image.dv == 216);
  assert(n->extra[0].image.cx == -68 && n->extra[1].image.cx == -60);
}

int main(void) {
  panel_default.local.scale.v[1] = 1;
  check_init();
  for (int kind = 0; kind < 2; kind++) {
    for (int i = 0; i <= 1000; i++)
      check_meter(kind, 1000, i);
    check_meter(kind, 100000, 99999);
    check_meter(kind, 100000, 100000);
  }
  for (int pos = 0; pos < 4; pos++) {
    for (int count = 1; count <= 3; count++)
      check_targets(pos, count, pos == 0 && count == 3);
    check_digits(pos, 0);
    check_digits(pos, 1);
    check_other_layers(pos);
  }
  return 0;
}
