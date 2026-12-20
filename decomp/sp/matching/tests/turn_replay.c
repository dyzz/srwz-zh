/* Convert the native planner's pointer fields to 32-bit EE addresses.
 * The preserved image is the table on entry. The result on return is
 * only available to the Python comparator, never to this process. */
#define SP_TIMELINE_REPLAY
#include "turn_cases.c"
#include <stddef.h>

_Static_assert(sizeof(ActionInfo) == 304 && sizeof(HitInfo) == 32 &&
                   sizeof(AttackInfo) == 16,
               "Action records are pointer-free");

static u32 base;
static u8 ctx[4296], table[2816];
static ActionInfo unchanged;

static u32 word_at(const u8 *b) {
  u32 result;
  memcpy(&result, b, 4);
  return result;
}

static int load_input(void) {
  if (!base || base > 0x2000000 - sizeof(ctx))
    return 0;
  for (int i = 0; i < 2; i++) {
    const u8 *raw = ctx + 80 + i * 1628;
    TeamInfo *team = &input.teams[i];
    team->key = word_at(raw + 1616);
    team->count = word_at(raw + 1620);
    for (int j = 0; j < 8; j++) {
      ActorInfo *member = &team->members[j];
      const u8 *m = raw + 8 + j * 200;
      member->profile.max_hp = word_at(m + 180);
      member->profile.hp = word_at(m + 184);
      member->profile.en = word_at(m + 188) >> 16;
      member->other = m[194];
    }
  }
  memcpy(input.actions, ctx + 3344, sizeof(input.actions));
  input.action_count = word_at(ctx + 4256);
  input.side = ctx[4260];
  input.recompute = ctx[4272];
  input.force_color = ctx[4282];
  input.sequence_mode = ctx[4288];
  if (input.action_count > 3 || input.side > 1)
    return 0;
  int slots = 2;
  for (u32 i = 0; i < input.action_count; i++) {
    ActionInfo *a = &input.actions[i];
    slots += 1 + (a->split != 0);
    if ((u32)a->side > 1 || slots > 6 || a->count > 4 || a->targets > 3 ||
        (a->split && a->layers > 2))
      return 0;
    for (u32 j = 0; j < a->count; j++)
      if (a->sources[j].member >= 8)
        return 0;
    if (a->split)
      for (u32 j = 0; j < a->layers; j++)
        if (a->split_sources[j].member >= 8 || a->split_hits[j].member >= 8)
          return 0;
    u32 count = (a->paired || a->triple) ? a->targets : (a->skip ? 2 : 1);
    if (!count)
      return 0;
    for (u32 j = 0; j < count; j++)
      if (a->hits[j].member >= 8)
        return 0;
  }
  return 1;
}

/* No trace pointer is dereferenced. Preexisting pointer values survive in
 * the EE buffer until the source writes null or a new action pointer. */
static void store_ptr(u8 *to, const void *p) {
  if (p == &unchanged)
    return;
  u32 addr = 0;
  if (p) {
    uintptr_t off = (uintptr_t)p - (uintptr_t)input.actions;
    assert(off < sizeof(input.actions));
    addr = base + 3344 + off;
  }
  memcpy(to, &addr, 4);
}

static void transfer_table(int output) {
  Timeline *l = &renderer.timeline;
#define COPY(p, b, len)                                                        \
  do {                                                                         \
    if (output)                                                                \
      memcpy((b), (p), (len));                                                 \
    else                                                                       \
      memcpy((p), (b), (len));                                                 \
  } while (0)
#define POINTER(p, b)                                                          \
  do {                                                                         \
    if (output)                                                                \
      store_ptr((b), (p));                                                     \
    else                                                                       \
      (p) = word_at(b) ? (void *)&unchanged : NULL;                            \
  } while (0)
  COPY(&l->size, table + 2808, 4);
  COPY(&l->index, table + 2812, 4);
  for (int i = 0; i < 6; i++) {
    u8 *r = table + i * 468;
    Turn *t = &l->turns[i];
    POINTER(t->action, r);
    COPY((u8 *)t + offsetof(Turn, side), r + 4, 12);
    COPY(&t->count, r + 464, 4);
    for (int j = 0; j < 2; j++) {
      u8 *s = r + 16 + j * 224;
      Shot *q = &t->shots[j];
      for (int k = 0; k < 4; k++) {
        Source *src = &q->sources[k];
        COPY(src, s + k * 28, 24);
        POINTER(src->info, s + k * 28 + 24);
      }
      COPY(&q->selected, s + 112, 4);
      COPY(&q->count, s + 116, 4);
      for (int k = 0; k < 3; k++) {
        Target *dst = &q->hits.targets[k];
        u8 *d = s + 120 + k * 32;
        COPY(dst, d, 24);
        POINTER(dst->info, d + 24);
        COPY((u8 *)dst + offsetof(Target, flag), d + 28, 4);
      }
      COPY(&q->hits.skip, s + 216, 4);
      COPY(&q->hits.count, s + 220, 4);
    }
  }
#undef COPY
#undef POINTER
}

int main(void) {
  const u32 one = 1;
  if (*(const u8 *)&one != 1)
    return 1;
  boundaries();
  test_plans();
  clear_input();
  if (fread(&base, sizeof(base), 1, stdin) != 1 ||
      fread(ctx, sizeof(ctx), 1, stdin) != 1 ||
      fread(table, sizeof(table), 1, stdin) != 1 || fgetc(stdin) != EOF ||
      !load_input())
    return 2;
  transfer_table(0);
  build_timeline(&active_battle);
  transfer_table(1);
  return fwrite(table, sizeof(table), 1, stdout) == 1 ? 0 : 3;
}
