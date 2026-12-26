/* Host adapter. No EE address is dereferenced. The caller checks the offset
 * table, key pointers, actor addresses, allocation and the observed PCs.
 * Bind the separately captured key records by index on the 64-bit host. */
#include "ak.h"
#include "build_children.c"
#include "cue_standard.c"
#include "image.c"
#include "key_reader.c"
#include "scene_tail.c"
#include "tag_binding.c"
#include "valid_tag.c"
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

_Static_assert(sizeof(Sprite) == 52 && sizeof(KeyHeader) == 4 &&
                   sizeof(Key) == 4 && sizeof(NodeTarget) == 8,
               "key fields");
_Static_assert(sizeof(ActionInfo) == 304 && sizeof(HitInfo) == 32 &&
                   sizeof(AttackInfo) == 16,
               "action fields");

Renderer renderer;
Actors actor_groups[2];
Turn turns[6];
int turn_index;
SceneLayer scene_layers[2];
char bad_hit_type[1];
static ActionInfo actions[6];
static Parent owner;
static Part part;
static u32 keys[256][19];
static Shadow shadows[255];
static int used;

/* References from release_scene, not on either tested path. */
void release_part(Part *p) { abort(); }
void reset_data(void *p) { abort(); }
void script_error(const char *fmt, ...) { abort(); }

static u32 get32(const u8 *src) {
  u32 n;
  memcpy(&n, src, sizeof(n));
  return n;
}

static void decode_turn(int index, const u8 *src) {
  Turn *t = &turns[index];
  memset(t, 0, sizeof(*t));
  t->action = &actions[index];
  t->side = get32(src + 4);
  t->kind = src[12];
  for (int k = 0; k < 2; k++) {
    const u8 *s = src + 16 + 224 * k;
    Shot *shot = &t->shots[k];
    for (int i = 0; i < 4; i++) {
      shot->sources[i].index = get32(s + i * 28);
      shot->sources[i].member = get32(s + i * 28 + 4);
    }
    shot->selected = get32(s + 112);
    shot->count = get32(s + 116);
    for (int i = 0; i < 3; i++) {
      Target *dst = &shot->hits.targets[i];
      dst->index = get32(s + 120 + i * 32);
      dst->member = get32(s + 124 + i * 32);
      dst->flag = s[148 + i * 32];
    }
    shot->hits.skip = get32(s + 216);
    shot->hits.count = get32(s + 220);
  }
}

Tag *reserve_tags(Bin *b, u16 n) {
  b->count = n;
  return &b->head;
}
void *queue_front(Queue *q) { return renderer.nodes; }
void *bin_at(Bin *b, u16 index) { return &renderer.nodes[index]; }
void bind_node_keys(AnimNode *node, Seq *seq, int i) {
  bind_keys(&node->keys, (KeyHeader *)keys[i + 1]);
}
void bind_view_keys(LayerInfo *view, u8 *seq) {
  bind_keys(&view->keys, (KeyHeader *)keys[0]);
}
Shadow *free_shadow(Renderer *r) { return &shadows[used++]; }

static void output_key(u8 *dst, const u8 *tags, const Keys *k) {
  memcpy(dst, tags, 8);
  dst[9] = (const u8 *)k->base - (const u8 *)k->header;
  dst[10] = (const u8 *)k->cursor - (const u8 *)k->base;
  memcpy(dst + 12, &k->to, 2);
  dst[14] = k->commands;
  memcpy(dst + 16, &k->next.image, 52);
}

/* Header + turn + eight shadow sizes + camera and node key streams.
 * Row 0 is reserved even for sequences without a camera. */
int replay_part(const u8 *in, int len, u8 *out, int cap) {
  if (len < 516)
    return -1;
  int n = in[0], layer = in[2];
  if (!n || layer >= 2 || in[4] >= 2 || in[10] >= 2 ||
      len != 516 + (n + 1) * 76 || cap != (n + 1) * 160)
    return -2;
  turn_index = 0;
  decode_turn(0, in + 16);
  actions[0].side = in[4];
  memset(&part, 0, sizeof(part));
  memset(&owner, 0, sizeof(owner));
  memset(renderer.nodes, 0, n * sizeof(AnimNode));
  memset(actor_groups, 0, sizeof(actor_groups));
  memset(out, 0, cap);
  used = 0;
  for (int i = 0; i < 8; i++) {
    Actor *actor = &actor_groups[i / 4].actors[i % 4];
    memcpy(&actor->shadow_w, in + 484 + 4 * i, 2);
    memcpy(&actor->shadow_h, in + 486 + 4 * i, 2);
  }
  memcpy(keys, in + 516, (n + 1) * 76);
  for (int i = 1; i < n; ++i) {
    const u8 *b = (const u8 *)keys[i + 1];
    if (b[0] >= i)
      return -3;
    if (b[1] >= 128 && b[1] <= 130) {
      Shot *s = &turns[0].shots[in[10]];
      int other = b[4], j = b[5];
      if (other > 1 || s->hits.count > 3 || s->count > 4)
        return -4;
      if ((unsigned)j < (other ? s->hits.count : s->count)) {
        int id = other ? s->hits.targets[j].index : s->sources[j].index;
        if (id >= 4 || (id < 0 && in[8] >= 4))
          return -5;
      }
    }
  }
  Seq seq = {0};
  memcpy(&seq, in, 2);
  part.cursor.seq = &seq;
  part.track.tags[2] = layer;
  part.tag_override = in[3];
  memcpy(owner.tags, in + 8, 8);
  LayerInfo *view = &renderer.scenes[layer];
  view->open.effect.extra = view->close.effect.extra = 1;
  scene_layers[layer].info = view;
  build_children(&part, &owner);
  if (in[1])
    output_key(out, view->tags, &view->keys);
  for (int i = 0; i < n; i++) {
    AnimNode *node = &renderer.nodes[i];
    u8 *dst = out + (i + 1) * 160;
    output_key(dst, node->tags, &node->keys);
    dst[8] =
        node->live == &owner ? 255 : (AnimNode *)node->live - renderer.nodes;
    if (i && node->keys.header->type == 129 && valid_tag(turns, node->tags)) {
      Actor *a = &actor_groups[node->tags[3]].actors[node->tags[0]];
      memcpy(dst + 68, &a->staging.local.translation, 12);
    }
    if (i && node->keys.header->type == 132 &&
        (view->open.effect.extra || view->close.effect.extra))
      return -6;
    if (node->child) {
      Shadow *s = (Shadow *)node->child;
      if (s->live != (Parent *)node || s->owner != &node->transform)
        return -7;
      dst[80] = s->type;
      memcpy(dst + 82, &s->w, 6);
      memcpy(dst + 88, s->tags, 8);
      memcpy(dst + 96, &s->sprite, 52);
      memcpy(dst + 148, &s->bank, 4);
    }
  }
  return n;
}

/* The dialogue selector is an independently matched function. Return only
 * its status and role-1 list type. Never provide the expected request here. */
static const u8 *replies;
static u8 *requests;
static int calls;
int append_cue(SceneData *d, CueArgs *a, u8 role, u8 id, s8 extra, u8 source,
               s8 slot) {
  if (calls >= 16)
    return 1;
  u8 *r = requests + calls * 14;
  r[0] = role;
  r[1] = id;
  r[2] = extra;
  r[3] = source;
  r[4] = slot;
  r[5] = a->side;
  r[6] = a->member;
  if (role == 3)
    memcpy(r + 7, &a->a, 6);
  if (role == 0 && !scene_layers[0].locked)
    r[13] = a->type;
  a->bank = role >= 2;
  a->source = source;
  if (role == 1)
    a->type = replies[calls * 2 + 1];
  return replies[calls++ * 2];
}

/* The side table only copies opaque identities. Never follow these pointers. */
static void side_ids(CueSide *side, u8 *p, int load) {
  ActorInfo **ids[5] = {&side->main, &side->previous, &side->members[0],
                        &side->members[1], &side->members[2]};
  for (int j = 0; j < 5; j++) {
    if (load)
      *ids[j] = (ActorInfo *)(uintptr_t)get32(p + 4 * j);
    else {
      u32 id = (uintptr_t)*ids[j];
      memcpy(p + 4 * j, &id, 4);
    }
  }
  if (load)
    side->team = (TeamInfo *)(uintptr_t)get32(p + 20);
  else {
    u32 id = (uintptr_t)side->team;
    memcpy(p + 20, &id, 4);
  }
}

int replay_cues(const u8 *in, int len, u8 *out, int cap) {
  if (len != 3348 || cap != 276 || in[3] >= 6)
    return -1;
  SceneLayer *s = &scene_layers[0];
  memset(s, 0, sizeof(*s));
  memset(out, 0, cap);
  s->script.current = in[0];
  s->locked = in[1];
  turn_index = in[3];
  for (int i = 0; i <= turn_index; i++) {
    decode_turn(i, in + 332 + 468 * i);
    actions[i].side = get32(in + 4 + 4 * i);
    Turn *t = &turns[i];
    if (i > 0 && i < turn_index && t->kind != 1) {
      int j = t->shots[0].selected;
      if (t->side > 1 || (unsigned)j >= 4 ||
          (unsigned)t->shots[0].sources[j].member >= 8)
        return -2;
    }
  }
  ActionInfo *a = &actions[turn_index];
  memcpy(a, in + 28, 304);
  Shot *q = &turns[turn_index].shots[0];
  if (turns[turn_index].side > 1 || a->count > 4 ||
      (unsigned)q->selected >= 4 || (unsigned)q->hits.skip >= 3 ||
      q->hits.count > 3)
    return -3;
  for (unsigned i = 0; i < (a->triple ? 3u : a->count); i++)
    if ((unsigned)q->sources[i].member >= 8)
      return -4;
  for (unsigned i = 0; !i || i < q->hits.count; i++)
    if ((unsigned)q->hits.targets[i].member >= 8)
      return -5;
  for (int i = 0; i < 2; i++) {
    const u8 *p = in + 3148 + i * 36;
    for (int j = 0; j < 8; j++)
      actor_groups[i].members[j] = (ActorInfo *)(uintptr_t)get32(p + 4 * j);
    actor_groups[i].team = (TeamInfo *)(uintptr_t)get32(p + 32);
    memcpy(out + 24 * i, in + 3268 + 24 * i, 24);
    side_ids(&s->data.sides[i], out + 24 * i, 1);
  }
  AttackInfo src;
  HitInfo hit;
  memcpy(&src, in + 3220, 16);
  memcpy(&hit, in + 3236, 32);
  if (hit.flag > 2)
    return -6;
  q->sources[q->selected].info = &src;
  q->hits.targets[q->hits.skip].info = &hit;
  calls = 0;
  replies = in + 3316;
  requests = out + 52;
  queue_standard_cues(s);
  for (int i = 0; i < 2; i++)
    side_ids(&s->data.sides[i], out + 24 * i, 0);
  out[48] = s->script.current;
  out[49] = calls;
  return calls;
}
